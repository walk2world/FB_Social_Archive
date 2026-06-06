import os
import re
import json
import logging
import shutil
from pathlib import Path
from datetime import datetime
from bs4 import BeautifulSoup

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class SocialMediaOrganizer:
    def __init__(self, target_root):
        self.target_root = Path(target_root)
        self.assets_root = self.target_root / "Assets"
        self.target_root.mkdir(parents=True, exist_ok=True)
        self.assets_root.mkdir(parents=True, exist_ok=True)
        self.posts_metadata = []
        
        # Load existing metadata if it exists
        json_path = self.target_root / "data.json"
        if json_path.exists():
            try:
                with open(json_path, 'r', encoding='utf-8') as f:
                    self.posts_metadata = json.load(f)
                logger.info(f"Loaded {len(self.posts_metadata)} existing records from data.json")
            except Exception as e:
                logger.warning(f"Failed to load existing data.json: {e}")

    def decode_mojibake(self, obj):
        """Fix Facebook/Instagram JSON encoding (mojibake)."""
        if isinstance(obj, str):
            try:
                # FB/IG JSON uses latin-1 to store UTF-8 bytes
                return obj.encode('latin-1').decode('utf-8')
            except (UnicodeEncodeError, UnicodeDecodeError):
                return obj
        elif isinstance(obj, list):
            return [self.decode_mojibake(item) for item in obj]
        elif isinstance(obj, dict):
            return {k: self.decode_mojibake(v) for k, v in obj.items()}
        return obj

    def parse_timestamp(self, ts):
        """Convert timestamp to ISO date."""
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")

    def parse_html_date(self, date_str):
        # Example: 1 月 06, 2026 9:12 上午 or 2026年6月3日 星期三上午2:12
        match = re.search(r'(\d{4})[年/](\d{1,2})[月/](\d{1,2})', date_str)
        if match:
            return f"{match.group(1)}-{match.group(2).zfill(2)}-{match.group(3).zfill(2)}"
        match = re.search(r'(\d{1,2})\s*月\s*(\d{1,2}),\s*(\d{4})', date_str)
        if match:
             return f"{match.group(3)}-{match.group(1).zfill(2)}-{match.group(2).zfill(2)}"
        return datetime.now().strftime("%Y-%m-%d")

    def clean_text(self, element):
        if not element:
            return ""
        
        # Create a copy to avoid modifying the original soup if used elsewhere
        import copy
        el = copy.copy(element)

        # 1. Handle Bold
        for bold in el.find_all(['b', 'strong']):
            text = bold.get_text().strip()
            if text: bold.replace_with(f" **{text}** ")
        
        # 2. Handle Italics
        for ital in el.find_all(['i', 'em']):
            text = ital.get_text().strip()
            if text: ital.replace_with(f" *{text}* ")

        # 3. Handle Links
        for a in el.find_all('a'):
            href = a.get('href', '')
            text = a.get_text().strip()
            if href and text:
                if href.startswith('http'):
                    a.replace_with(f" [{text}]({href}) ")
                else:
                    a.replace_with(text)
        
        # 4. Handle Line Breaks
        for br in el.find_all('br'):
            br.replace_with("\n")

        # Get text with better spacing, then clean up extra whitespaces
        text = el.get_text(separator='\n').strip()
        # Clean up multiple spaces around markdown markers
        text = re.sub(r' \*\* ', ' **', text)
        text = re.sub(r' \*\* ', '** ', text)
        return text

    def process_fb_json(self, json_path):
        logger.info(f"Processing FB JSON from {json_path}")
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            data = self.decode_mojibake(data)
        for entry in data:
            timestamp = entry.get('timestamp')
            if not timestamp: continue
            date_iso = self.parse_timestamp(timestamp)
            title = entry.get('title', 'Untitled Post')
            content = ""
            media_links = []
            entry_data = entry.get('data', [])
            for d in entry_data:
                if 'post' in d: content = d['post']
                elif 'update' in d: content = d['update']
            attachments = entry.get('attachments', [])
            for attachment in attachments:
                for item in attachment.get('data', []):
                    media = item.get('media', {})
                    uri = media.get('uri')
                    if uri: media_links.append(uri)
            self.save_post(date_iso.split('-')[0], date_iso, title, content, media_links, [], "Facebook", json_path)

    def process_fb_html(self, html_path, source_name="Facebook"):
        logger.info(f"Processing {source_name} HTML from {html_path}")
        with open(html_path, 'r', encoding='utf-8') as f:
            soup = BeautifulSoup(f, 'html.parser')
        posts = soup.find_all('section', class_='_a6-g') or soup.find_all('div', class_='uiBoxWhite')
        for post in posts:
            title_elem = post.find(['h2', 'h1'])
            title = self.clean_text(title_elem).split('\n')[0][:50] if title_elem else "Untitled Post"
            content_elem = post.find('div', class_='_a6-p')
            content = self.clean_text(content_elem)
            date_elem = post.find('footer') or post.find('aside') or post.find('div', class_='_3-94')
            date_str = self.clean_text(date_elem)
            date_iso = self.parse_html_date(date_str)
            media_links = []
            if content_elem:
                for img in content_elem.find_all('img'):
                    src = img.get('src')
                    if src: media_links.append(src)
            self.save_post(date_iso.split('-')[0], date_iso, title, content, media_links, [], source_name, html_path)

    def process_ig_json(self, json_path):
        logger.info(f"Processing IG JSON from {json_path}")
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            posts = data.get('posts', []) if isinstance(data, dict) else data
            posts = self.decode_mojibake(posts)
        for entry in posts:
            media_list = entry.get('media', []) or ([entry] if 'uri' in entry else [])
            for media in media_list:
                timestamp = media.get('creation_timestamp')
                if not timestamp: continue
                date_iso = self.parse_timestamp(timestamp)
                title = media.get('title', 'Instagram Post')
                content = media.get('title', '')
                media_links = [media.get('uri')] if media.get('uri') else []
                self.save_post(date_iso.split('-')[0], date_iso, title, content, media_links, [], "Instagram", json_path)

    def save_post(self, year, date, title, content, media_links, comments, source, original_path):
        # Avoid duplicates in metadata
        for meta in self.posts_metadata:
            if meta['date'] == date and meta['title'] == title and meta['source'] == source:
                return

        post_dir = self.target_root / year
        post_dir.mkdir(exist_ok=True)
        clean_title = re.sub(r'[\\/*?:"<>|]', "_", title).strip() or "Untitled"
        clean_title = clean_title[:50]
        safe_filename = f"{date}-{clean_title}"
        file_path = post_dir / f"{safe_filename}.md"
        counter = 1
        while file_path.exists():
            file_path = post_dir / f"{safe_filename}_{counter}.md"
            counter += 1
        assets_dir = self.assets_root / year / safe_filename
        if media_links: assets_dir.mkdir(parents=True, exist_ok=True)
        updated_content = content
        for media_src in media_links:
            if not media_src: continue
            # Handle both JSON (deep) and HTML (shallow) relative paths
            orig_media_path = Path(original_path).parent / media_src
            if not orig_media_path.exists():
                orig_media_path = Path(original_path).parent.parent.parent / media_src
            if orig_media_path.exists():
                dest_media_path = assets_dir / orig_media_path.name
                shutil.copy2(orig_media_path, dest_media_path)
                rel_link = os.path.relpath(dest_media_path, post_dir)
                updated_content += f"\n\n![media]({rel_link})"
        frontmatter = f"---\ntitle: \"{title}\"\ndate: {date}\nsource: {source}\noriginal_path: {original_path}\ntags: [\"#social_import\"]\n---\n\n"
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(frontmatter + updated_content)
        self.posts_metadata.append({
            "date": date, "title": title, "source": source,
            "path": os.path.relpath(file_path, self.target_root).replace('\\', '/')
        })
        logger.info(f"Saved post: {file_path}")

    def finalize(self):
        self.posts_metadata.sort(key=lambda x: x['date'], reverse=True)
        # Save JSON
        json_path = self.target_root / "data.json"
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(self.posts_metadata, f, ensure_ascii=False, indent=2)
        
        # Build data for JS with embedded content to bypass CORS
        js_data = []
        # Also build content for Chronicle.md
        chronicle_md_content = "# 📜 社交媒體編年史\n\n> 這是你所有社交媒體貼文的總索引 (由 AI 自動產生)。\n\n| 日期 | 標題 | 來源 |\n| :--- | :--- | :--- |\n"
        
        for item in self.posts_metadata:
            full_item = item.copy()
            md_path = self.target_root / item['path']
            if md_path.exists():
                with open(md_path, 'r', encoding='utf-8') as f:
                    raw_content = f.read()
                    # Remove frontmatter for cleaner rendering in JS
                    clean_content = re.sub(r'^---[\s\S]*?---', '', raw_content).strip()
                    full_item['content'] = clean_content
                
                # Add to Chronicle.md (Escape pipe for markdown tables)
                display_title = item['title'].replace('|', '\|')
                chronicle_md_content += f"| {item['date']} | [[{item['path']}\\|{display_title}]] | {item['source']} |\n"
            else:
                full_item['content'] = "內容載入失敗。"
            js_data.append(full_item)

        # Save JS
        js_path = self.target_root / "data.js"
        with open(js_path, 'w', encoding='utf-8') as f:
            f.write(f"var social_data = {json.dumps(js_data, ensure_ascii=False)};")
            
        # Save Chronicle.md
        chronicle_md_path = self.target_root / "Chronicle.md"
        with open(chronicle_md_path, 'w', encoding='utf-8') as f:
            f.write(chronicle_md_content)
            
        logger.info(f"Generated summary: {json_path}, {js_path}, and {chronicle_md_path}")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Organize FB/IG exports into Markdown.")
    parser.add_argument("--fb", type=str, help="Path to Facebook export root (folder containing your_facebook_activity)")
    parser.add_argument("--ig", type=str, help="Path to Instagram export root")
    parser.add_argument("--out", type=str, default="Projects/Personal/Social_Archive", help="Output root")
    args = parser.parse_args()
    organizer = SocialMediaOrganizer(args.out)
    if args.fb:
        fb_p = Path(args.fb)
        p_json = fb_p / "your_facebook_activity" / "posts" / "your_posts_1.json"
        p_html = fb_p / "your_facebook_activity" / "posts" / "your_posts__check_ins__photos_and_videos_1.html"
        p_notes = fb_p / "your_facebook_activity" / "other_activity" / "notes.html"
        
        if p_json.exists(): organizer.process_fb_json(p_json)
        elif p_html.exists(): organizer.process_fb_html(p_html)
        
        if p_notes.exists():
            organizer.process_fb_html(p_notes, "Facebook Notes")
    if args.ig:
        ig_p = Path(args.ig)
        p_json = ig_p / "your_instagram_activity" / "posts" / "posts_1.json"
        p_html = ig_p / "your_instagram_activity" / "media" / "posts_1.html"
        if p_json.exists(): organizer.process_ig_json(p_json)
        elif p_html.exists(): organizer.process_fb_html(p_html, "Instagram")
    organizer.finalize()
