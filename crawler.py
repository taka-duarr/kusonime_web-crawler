import requests
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import json
from urllib.parse import urljoin
import threading
import re
import gzip
import brotli
from datetime import datetime
from io import BytesIO
import os

class KusonimeCrawler:
    def __init__(self, base_url, max_workers=3, max_anime=20):
        self.base_url = base_url
        self.max_workers = max_workers
        self.max_anime = max_anime
        self.anime_list = []
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8',
            'Accept-Language': 'id,en;q=0.9,en-US;q=0.8',
            'Accept-Encoding': 'gzip, deflate, br',
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
        })

    def decode_response(self, response):
        content = response.content
        enc = response.headers.get('Content-Encoding', '').lower()
        try:
            if 'br' in enc:
                content = brotli.decompress(content)
            elif 'gzip' in enc:
                content = gzip.decompress(content)
        except Exception:
            pass

        encodings = ['utf-8', 'latin-1', 'iso-8859-1', 'cp1252']
        for e in encodings:
            try:
                return content.decode(e)
            except Exception:
                continue
        return content.decode('utf-8', errors='replace')

    def get_anime_links_from_homepage(self):
        try:
            all_anime_links = []
            pages_to_scan = max(2, (self.max_anime // 10) + 2)

            for page in range(1, pages_to_scan + 1):
                if page == 1:
                    url = self.base_url
                else:
                    url = f"{self.base_url}page/{page}/"

                if len(all_anime_links) >= self.max_anime:
                    break

                resp = self.session.get(url, timeout=15)
                resp.raise_for_status()
                html = self.decode_response(resp)
                soup = BeautifulSoup(html, 'html.parser')

                selectors = [
                    'h2 a',
                    '.entry-title a',
                    'article h2 a',
                    '.post-title a',
                    'a[rel="bookmark"]',
                ]

                for selector in selectors:
                    for link in soup.select(selector):
                        href = link.get('href')
                        if href:
                            full = href if href.startswith('http') else urljoin(self.base_url, href)
                            if 'kusonime' in full and full not in all_anime_links:
                                all_anime_links.append(full)

            return list(dict.fromkeys(all_anime_links))[:self.max_anime]
        except Exception as e:
            print("Error getting links:", e)
            return []

    def clean_genre(self, genre_text):
        if not genre_text:
            return []
        clean_text = re.sub(r'Seasons.*', '', genre_text, flags=re.IGNORECASE)
        clean_text = re.sub(r'Producers.*', '', clean_text, flags=re.IGNORECASE)
        clean_text = re.sub(r'Type.*', '', clean_text, flags=re.IGNORECASE)
        clean_text = re.sub(r'Status.*', '', clean_text, flags=re.IGNORECASE)
        genres = [g.strip() for g in clean_text.split(',')]
        valid = []
        for g in genres:
            if 2 < len(g) < 25 and not g.isdigit() and not any(k in g.lower() for k in ['season','producer','type','status','episode']):
                valid.append(g)
        return valid[:5]

    def extract_title(self, soup):
        selectors = ['h1.entry-title', 'h1.title', 'h1', '.entry-header h1', 'title']
        for s in selectors:
            el = soup.select_one(s)
            if el:
                title = el.get_text().strip()
                title = re.sub(r'\s*[–\-]\s*Kusonime.*$', '', title)
                title = re.sub(r'\s*Batch\s*$', '', title)
                title = re.sub(r'\s*Subtitle Indonesia.*$', '', title)
                title = re.sub(r'\s*BD\s*$', '', title)
                if title and len(title) > 3:
                    return title
        return "Unknown Title"

    def extract_japanese_title(self, soup):
        full = soup.get_text()
        labels = ["Genre","Seasons","Producers","Type","Status","Total Episode","Score","Duration","Released on","Credit","Download","Sinopsis"]
        stop = "|".join(labels)
        patterns = [
            r'Japanese\s*[:\-]\s*(.*?)(?=\s*(?:' + stop + r')\s*[:\-]|\n|$)',
            r'Judul\s*Japan\s*[:\-]\s*(.*?)(?=\s*(?:' + stop + r')\s*[:\-]|\n|$)',
            r'Japanese Title\s*[:\-]\s*(.*?)(?=\s*(?:' + stop + r')\s*[:\-]|\n|$)'
        ]
        for p in patterns:
            m = re.search(p, full, re.IGNORECASE | re.DOTALL)
            if m:
                return m.group(1).strip()
        return ""

    def extract_score(self, soup):
        full = soup.get_text()
        for pattern in [r'Score\s*[:\-]\s*([\d.]+)', r'Rating\s*[:\-]\s*([\d.]+)', r'Skor\s*[:\-]\s*([\d.]+)']:
            m = re.search(pattern, full, re.IGNORECASE)
            if m:
                try:
                    s = float(m.group(1))
                    if 0 <= s <= 10:
                        return str(m.group(1))
                except:
                    pass
        return "N/A"

    def extract_genre(self, soup):
        full = soup.get_text()
        labels = ["Seasons","Producers","Type","Status","Total Episode","Score","Duration","Released on","Credit","Download","Sinopsis","Japanese"]
        stop = "|".join(labels)
        pattern = r'Genre\s*[:\-]\s*(.*?)(?=\s*(?:' + stop + r')\s*[:\-]|\n|$)'
        m = re.search(pattern, full, re.IGNORECASE | re.DOTALL)
        if m:
            return m.group(1).strip()
        return ""

    def extract_info(self, soup, info_type):
        full = soup.get_text()
        labels = ["Genre","Seasons","Producers","Type","Status","Total Episode","Score","Duration","Released on","Credit","Download","Sinopsis","Japanese"]
        stop_labels = [label for label in labels if label.lower() != info_type.lower()]
        stop_pattern = "|".join(stop_labels)
        if info_type.lower() == 'released on':
            pattern = r'Released on\s*[:\-]\s*(.*?)(?=\s*(?:' + stop_pattern + r')\s*[:\-]|\.|$)'
        else:
            pattern = rf'{info_type}s?\s*[:\-]\s*(.*?)(?=\s*(?:{stop_pattern})\s*[:\-]|\n|$)'
        m = re.search(pattern, full, re.IGNORECASE | re.DOTALL)
        if m:
            info = re.sub(r'[\n\r\t]', ' ', m.group(1)).strip()
            if info_type.lower() == 'released on':
                dm = re.search(r'([A-Za-z]{3,9}\s+\d{1,2},\s+\d{4})', info)
                if dm:
                    info = dm.group(1)
                else:
                    info = info.split(',')[0].strip()[:20]
            if len(info) > 50:
                info = info.split('\n')[0].strip()
            return info[:50]
        return "Unknown"

    def extract_synopsis(self, soup):
        full = soup.get_text()
        main_pattern = r'(?:Released on|Duration):[^.]*\.\s*(.*?)(?=\s*(?:Download|Credit|Matikan ADBLOCK))'
        m = re.search(main_pattern, full, re.IGNORECASE | re.DOTALL)
        if m:
            raw = m.group(1).strip()
            syn = re.sub(r'[\n\r\t]', ' ', raw)
            syn = re.sub(r'\s+', ' ', syn)
            syn = re.sub(r'Credit\s*:.*', '', syn, flags=re.IGNORECASE)
            syn = re.sub(r'Facebook.*', '', syn, flags=re.IGNORECASE)
            syn = re.sub(r'Twitter.*', '', syn, flags=re.IGNORECASE)
            syn = syn.strip()
            if len(syn) > 50:
                return syn
        return "Sinopsis tidak tersedia."

    def extract_image(self, soup, url):
        selectors = ['img.attachment-post-thumbnail', 'img.wp-post-image', '.post-thumbnail img', '.entry-content img', 'img[src*="kusonime"]']
        for sel in selectors:
            for element in soup.select(sel):
                src = element.get('src') or element.get('data-src')
                if src and 'placeholder' not in src.lower() and 'iklan' not in src.lower() and '.gif' not in src.lower():
                    return urljoin(url, src)
        return ""

    def extract_download_groups(self, soup):
        download_links = []
        boxes = soup.select('.smokeddlrh')
        if not boxes:
            return []
        for box in boxes:
            title = box.select_one('.smoke_title').get_text().strip() if box.select_one('.smoke_title') else 'Download'
            rows = box.select('.smoke_link')
            for row in rows:
                quality = row.find('strong').get_text().strip() if row.find('strong') else 'Unknown'
                for a in row.find_all('a', href=True):
                    download_links.append({
                        'server': a.get_text().strip(),
                        'url': a.get('href'),
                        'quality': quality,
                        'text': f"{title} - {quality}"
                    })
        return download_links

    def extract_download_fallback(self, soup):
        download_links = []
        keywords = ['mega', 'google', 'drive', 'mediafire', 'zippy', 'uptobox', 'acefile', 'terabox', 'pixeldrain', 'megaup']
        for a in soup.find_all('a', href=True):
            href = a['href']
            text = (a.get_text() or '').lower()
            if href and href.startswith('http') and any(k in text or k in href.lower() for k in keywords) and 'kusonime' not in href and 'facebook.com' not in href:
                parent_text = a.parent.get_text().lower() if a.parent else text
                quality = self.extract_quality_simple(parent_text)
                server = self.extract_server_simple(text, href)
                if not any(d['url'] == href for d in download_links):
                    download_links.append({'server': server, 'url': href, 'quality': quality, 'text': a.get_text().strip()[:60]})
        return download_links

    def extract_quality_simple(self, text):
        t = (text or "").lower()
        patterns = [
            ('1080p', ['1080p','1080','full hd','fhd']),
            ('720p', ['720p','720','hd ready']),
            ('480p', ['480p','480','sd']),
            ('360p', ['360p','360']),
            ('Subtitle', ['subtitle','sub only']),
            ('HD', ['hd','high quality'])
        ]
        for q, kws in patterns:
            for kw in kws:
                if kw in t:
                    return q
        m = re.search(r'(\d{3,4}p)', text or "", re.IGNORECASE)
        if m:
            return m.group(1).lower()
        return 'Standard'

    def extract_server_simple(self, text, href):
        t = (text or "").lower()
        h = (href or "").lower()
        if 'mega' in h or 'mega' in t:
            return 'MEGA'
        if 'drive.google' in h or 'google' in t or 'drive' in t:
            return 'Google Drive'
        if 'mediafire' in h:
            return 'MediaFire'
        if 'terabox' in h or 'terabox' in t:
            return 'TeraBox'
        if 'pixeldrain' in h:
            return 'PixelDrain'
        if 'hxfile' in h:
            return 'HxFileco'
        if 'megaup' in h:
            return 'Megaup'
        if 'zippy' in t:
            return 'ZippyShare'
        clean = re.sub(r'[\d.p]', '', text or "").strip()
        if 2 < len(clean) < 15:
            return clean.title()
        return 'Other Server'

    def group_links_by_quality(self, download_links):
        qmap = {}
        for d in download_links:
            q = d.get('quality', 'Standard')
            qmap.setdefault(q, []).append(d)
        order = {'1080p':5,'720p':4,'480p':3,'360p':2,'Subtitle':1,'Standard':0}
        sorted_qualities = sorted(qmap.keys(), key=lambda x: order.get(x, -1), reverse=True)
        res = []
        for q in sorted_qualities:
            links = qmap[q]
            server_order = {'Google Sharer':1,'Google Drive':2,'PixelDrain':3,'TeraBox':4,'HxFileco':5,'Mega.nz':6,'Megaup':7,'MediaFire':8}
            links.sort(key=lambda x: server_order.get(x.get('server'), 99))
            res.append({'quality': q, 'links': links})
        return res

    def extract_anime_info_smart(self, soup, url):
        info = {
            'url': url,
            'title': self.extract_title(soup),
            'japanese_title': self.extract_japanese_title(soup),
            'score': self.extract_score(soup),
            'genre': [],
            'season': self.extract_info(soup, 'season'),
            'producer': self.extract_info(soup, 'producer'),
            'type': self.extract_info(soup, 'type'),
            'total_episode': self.extract_info(soup, 'total episode'),
            'duration': self.extract_info(soup, 'duration'),
            'released_on': self.extract_info(soup, 'released on'),
            'synopsis': self.extract_synopsis(soup),
            'download_links': [],
            'image_url': self.extract_image(soup, url),
            'status': self.extract_info(soup, 'status'),
        }
        raw_genre = self.extract_genre(soup)
        info['genre'] = self.clean_genre(raw_genre)
        info['download_links'] = self.extract_all_download_links(soup)
        return info

    def extract_all_download_links(self, soup):
        groups = self.extract_download_groups(soup)
        if groups:
            return self.group_links_by_quality(groups)
        fallback = self.extract_download_fallback(soup)
        if fallback:
            return self.group_links_by_quality(fallback)
        return []

    def crawl_anime_page(self, url):
        try:
            start = time.time()
            resp = self.session.get(url, timeout=25)
            resp.raise_for_status()
            html = self.decode_response(resp)
            soup = BeautifulSoup(html, 'html.parser')
            anime_info = self.extract_anime_info_smart(soup, url)
            if anime_info and anime_info.get('title') and anime_info['title'] != "Unknown Title":
                anime_info['crawl_time'] = round(time.time() - start, 3)
                return anime_info
        except Exception as e:
            print(f"Error crawl page {url}: {str(e)[:80]}")
        return None

    def crawl_anime(self):
        start_all = time.time()
        urls = self.get_anime_links_from_homepage()
        if not urls:
            return 0, 0
        successful = []
        with ThreadPoolExecutor(max_workers=self.max_workers) as ex:
            futures = {ex.submit(self.crawl_anime_page, u): u for u in urls}
            completed = 0
            for fut in as_completed(futures):
                res = fut.result()
                if res:
                    successful.append(res)
                completed += 1
                print(f"Progress: {completed}/{len(urls)}")
        self.anime_list = successful
        total_time = round(time.time() - start_all, 3)
        self.save_results(total_time)
        return total_time, len(self.anime_list)

    def save_results(self, execution_time):
        output = {
            'crawling_time': execution_time,
            'anime_found': len(self.anime_list),
            'max_workers': self.max_workers,
            'max_anime': self.max_anime,
            'anime_list': self.anime_list
        }
        with open('kusonime_results.json', 'w', encoding='utf-8') as f:
            json.dump(output, f, indent=2, ensure_ascii=False)

        total_dl = sum(len(qg.get('links', [])) for a in self.anime_list for qg in a.get('download_links', []))
        print(f"Saved JSON: kusonime_results.json | anime: {len(self.anime_list)} | download links: {total_dl}")

def generate_html_report():
    """Generate HTML report dengan card sederhana dan modal detail"""
    try:
        with open('kusonime_results.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        print("File hasil crawling tidak ditemukan.")
        return

    def get_sort_date(anime_item):
        date_str = anime_item.get('released_on', 'Unknown')
        if date_str == 'Unknown':
            return datetime.min
        try:
            return datetime.strptime(date_str, '%b %d, %Y')
        except ValueError:
            return datetime.min

    data['anime_list'].sort(key=get_sort_date, reverse=True)

    all_genres = set()
    total_downloads = 0
    for anime in data['anime_list']:
        for genre in anime.get('genre', []):
            all_genres.add(genre)
        
        for quality_group in anime.get('download_links', []):
            total_downloads += len(quality_group.get('links', []))

    sorted_genres = sorted(list(all_genres))
    genre_options_html = '<option value="">Semua Genre</option>'
    for genre in sorted_genres:
        genre_options_html += f'<option value="{genre.lower()}">{genre}</option>'
    
    html_content = f'''
    <!DOCTYPE html>
    <html lang="id">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Kusonime Crawler - Anime Collection</title>
        <link rel="stylesheet" href="style.css">
    </head>
    <body>
        <div class="container">
            <div class="header">
                <h1>🎌 BLACK OTAKU 🎌</h1>
                <p>Temukan dan download anime favorit Anda dengan mudah</p>
            </div>
            
            <div class="filter-container">
                 <input type="text" id="searchBar" onkeyup="filterItems()" placeholder="Cari judul anime...">
                 <select id="genreFilter" onchange="filterItems()">
                    {genre_options_html}
                 </select>
            </div>
            
            <div class="stats">
                <div class="stat-card">
                    <div class="stat-number">{data['crawling_time']:.2f}s</div>
                    <div>Waktu Eksekusi</div>
                </div>
                <div class="stat-card">
                    <div class="stat-number">{data['anime_found']}</div>
                    <div>Total Anime</div>
                </div>
                <div class="stat-card">
                    <div class="stat-number">{total_downloads}</div>
                    <div>Link Download</div>
                </div>
            </div>
            
            <h2 style="color: white; text-align: center; margin-bottom: 20px; font-size: 1.8em;">
            Koleksi Anime Terbaru
            </h2>
            
            <div class="anime-grid" id="animeGrid">
    '''
    
    # Generate anime cards
    for i, anime in enumerate(data['anime_list']):
        image_url = anime.get('image_url', 'https://via.placeholder.com/300x200?text=No+Image')
        genres_html = ''.join([f'<span class="genre-tag">{genre}</span>' for genre in anime.get('genre', [])[:3]])
        
        genre_data_string = ",".join(anime.get('genre', [])).lower()
        
        html_content += f'''
                <div class="anime-card" data-index="{i}" data-genres="{genre_data_string}">
                    <img src="{image_url}" alt="{anime.get('title', 'Unknown')}" class="anime-image" 
                         onerror="this.src='https://via.placeholder.com/300x200?text=No+Image'">
                    <div class="anime-info">
                        <div class="anime-title">{anime.get('title', 'Unknown Title')}</div>
                        <div class="anime-meta">
                            <span class="type">{anime.get('type', 'Unknown')}</span>
                            <span class="score">⭐ {anime.get('score', 'N/A')}</span>
                        </div>
                        <div class="genres">
                            {genres_html}
                        </div>
                        <button class="view-details" data-index="{i}">
                            📖 Lihat Detail & Download
                        </button>
                    </div>
                </div>
        '''
    
    html_content += '''
            </div>
            
            <div id="animeModal" class="modal">
                <div class="modal-content">
                    <div class="modal-header">
                        <button class="close-modal" onclick="closeModal()">&times;</button>
                        <div class="modal-title" id="modalTitle"></div>
                    </div>
                    <div class="modal-body" id="modalBody">
                        </div>
                </div>
            </div>
            
            <div class="footer">
                <p style="margin-top: 10px; font-size: 0.9em;">Data sumber: Kusonime.com</p>
            </div>
        </div>
    '''
    
    anime_data_json = json.dumps(data['anime_list'], ensure_ascii=False, default=str)

    html_content += '''
        <script>
    '''
    
    html_content += f'    const animeData = {anime_data_json};\n'

    html_content += f'''
            // Event delegation untuk menangani klik
            document.getElementById('animeGrid').addEventListener('click', function(event) {{
                const button = event.target.closest('.view-details');
                if (button) {{
                    const index = parseInt(button.getAttribute('data-index'));
                    showAnimeDetail(index);
                    event.stopPropagation();
                    return;
                }}
                
                const card = event.target.closest('.anime-card');
                if (card && !event.target.closest('.view-details')) {{
                    const index = parseInt(card.getAttribute('data-index'));
                    showAnimeDetail(index);
                }}
            }});
            
            // FUNGSI PENCARIAN
            function filterItems() {{
                let titleFilter = document.getElementById('searchBar').value.toLowerCase();
                let genreFilter = document.getElementById('genreFilter').value.toLowerCase();
                
                let grid = document.getElementById('animeGrid');
                let cards = grid.getElementsByClassName('anime-card');
                
                for (let i = 0; i < cards.length; i++) {{
                    let card = cards[i];
                    
                    let titleElement = card.querySelector('.anime-title');
                    let title = titleElement.textContent || titleElement.innerText;
                    let genres = card.getAttribute('data-genres'); // -> "action,comedy,drama"
                    
                    const titleMatch = title.toLowerCase().indexOf(titleFilter) > -1;
                    const genreMatch = (genreFilter === "") || (genres.indexOf(genreFilter) > -1);
                    
                    if (titleMatch && genreMatch) {{
                        card.style.display = "";
                    }} else {{
                        card.style.display = "none";
                    }}
                }}
            }}
            
            // FUNGSI MODAL
            function showAnimeDetail(index) {{
                try {{
                    const anime = animeData[index];
                    const modal = document.getElementById('animeModal');
                    const modalTitle = document.getElementById('modalTitle');
                    const modalBody = document.getElementById('modalBody');
                    
                    modalTitle.textContent = anime.title || 'Unknown Title';
                    
                    let totalLinks = 0;
                    if (anime.download_links) {{
                        anime.download_links.forEach(qualityGroup => {{
                            totalLinks += qualityGroup.links.length;
                        }});
                    }}
                    
                    let modalContent = '';
                    
                    modalContent += '<div class="modal-grid">';
                    modalContent += '<div>';
                    modalContent += '<img src="' + (anime.image_url || 'https://via.placeholder.com/300x200?text=No+Image') + '" ';
                    modalContent += 'alt="' + (anime.title || '') + '" class="modal-image" ';
                    modalContent += 'onerror="this.src=\\'https://via.placeholder.com/300x200?text=No+Image\\'">';
                    modalContent += '</div>';
                    modalContent += '<div>';
                    
                    modalContent += '<div class="modal-info">';
                    modalContent += '<div class="info-item"><div class="info-label">Score</div><div>⭐ ' + (anime.score || 'N/A') + '</div></div>';
                    modalContent += '<div class="info-item"><div class="info-label">Type</div><div>' + (anime.type || 'Unknown') + '</div></div>';
                    modalContent += '<div class="info-item"><div class="info-label">Season</div><div>' + (anime.season || 'Unknown') + '</div></div>';
                    modalContent += '<div class="info-item"><div class="info-label">Episodes</div><div>' + (anime.total_episode || 'Unknown') + '</div></div>';
                    modalContent += '<div class="info-item"><div class="info-label">Status</div><div>' + (anime.status || 'Unknown') + '</div></div>';
                    modalContent += '<div class="info-item"><div class="info-label">Duration</div><div>' + (anime.duration || 'Unknown') + '</div></div>';
                    
                    // Tambahkan "Released on" yang baru
                    modalContent += '<div class="info-item"><div class="info-label">Released on</div><div>' + (anime.released_on || 'Unknown') + '</div></div>';
                    
                    modalContent += '</div>';
                    
                    modalContent += '<div class="genres">';
                    if (anime.genre && anime.genre.length > 0) {{
                        anime.genre.forEach(genre => {{
                            modalContent += '<span class="genre-tag">' + genre + '</span>';
                        }});
                    }}
                    modalContent += '</div>';
                    
                    modalContent += '</div>';
                    modalContent += '</div>';
                    
                    modalContent += '<div class="synopsis">';
                    modalContent += '<strong>📖 Sinopsis:</strong><br>';
                    modalContent += (anime.synopsis || 'Sinopsis tidak tersedia.');
                    modalContent += '</div>';
                    
                    modalContent += '<div class="download-section">';
                    modalContent += '<div class="download-title">';
                    modalContent += '📥 Download Links (' + totalLinks + ' links tersedia)';
                    modalContent += '</div>';
                    
                    // LOGIKA TABEL DOWNLOAD (GROUP BY QUALITY)
                    if (anime.download_links && anime.download_links.length > 0) {{
                        
                        modalContent += `
                            <div class="download-group">
                                <table class="download-table">
                                    <tbody>
                        `;
                        
                        anime.download_links.forEach(qualityGroup => {{
                            modalContent += `
                                <tr>
                                    <td style="width: 100px;">
                                        <span class="quality-label-box">${{qualityGroup.quality}}</span>
                                    </td>
                                    <td>
                                        <div class="server-links-list">
                            `;
                            
                            qualityGroup.links.forEach((link, index) => {{
                                modalContent += `
                                    <a href="${{link.url}}" class="server-link-item" target="_blank">${{link.server}}</a>
                                `;
                                if (index < qualityGroup.links.length - 1) {{
                                    modalContent += `<span class="server-separator"> | </span>`;
                                }}
                            }});
                            
                            modalContent += `
                                        </div>
                                    </td>
                                </tr>
                            `;
                        }});

                        modalContent += `
                                    </tbody>
                                </table>
                            </div>
                        `;

                    }} else {{
                        modalContent += `
                            <div class="no-downloads">
                                Tidak ada link download yang tersedia untuk anime ini.
                            </div>
                        `;
                    }}
                    
                    modalContent += '</div>';
                    modalBody.innerHTML = modalContent;
                    modal.style.display = 'block';
                    document.body.style.overflow = 'hidden';
                    
                }} catch (error) {{
                    console.error('Error in showAnimeDetail:', error);
                    alert('Terjadi error: ' + error.message);
                }}
            }}
            
            function closeModal() {{
                const modal = document.getElementById('animeModal');
                modal.style.display = 'none';
                document.body.style.overflow = 'auto';
            }}

            window.onclick = function(event) {{
                const modal = document.getElementById('animeModal');
                if (event.target === modal) {{
                    closeModal();
                }}
            }}

            document.addEventListener('keydown', function(event) {{
                if (event.key === 'Escape') {{
                    closeModal();
                }}
            }});
        </script>
    </body>
    </html>
    '''
    
    with open('kusonime_report.html', 'w', encoding='utf-8') as f:
        f.write(html_content)
    
    print("Laporan HTML berhasil dibuat: kusonime_report.html")