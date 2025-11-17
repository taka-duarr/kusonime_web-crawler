from flask import Flask, render_template, request, redirect, jsonify, send_from_directory
import threading
import os
import json
from crawler import KusonimeCrawler, generate_html_report
from apscheduler.schedulers.background import BackgroundScheduler


app = Flask(__name__, template_folder='templates')

admin_settings = {
    "max_workers": 3,
    "max_anime": 20,
    "last_status": "idle",
    "last_run_time": None
}

crawler_thread = None
crawler_lock = threading.Lock()

RESULT_FILE = 'kusonime_results.json'

def load_settings_from_results():
    if os.path.exists(RESULT_FILE):
        try:
            with open(RESULT_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                admin_settings['max_workers'] = data.get('max_workers', admin_settings['max_workers'])
                admin_settings['max_anime'] = data.get('max_anime', admin_settings['max_anime'])
        except Exception as e:
            print("ERROR loading settings:", e)


load_settings_from_results()

@app.route('/style.css')
def serve_css():
    return send_from_directory('.', 'style.css')

@app.route('/')
def admin_page():
    return render_template('admin.html', settings=admin_settings)

@app.route('/set-settings', methods=['POST'])
def set_settings():
    try:
        admin_settings["max_workers"] = int(request.form["workers"])
        admin_settings["max_anime"] = int(request.form["animes"])

        if os.path.exists(RESULT_FILE):
            with open(RESULT_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
        else:
            data = {}

        data["max_workers"] = admin_settings["max_workers"]
        data["max_anime"] = admin_settings["max_anime"]

        with open(RESULT_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    except Exception as e:
        print("ERROR saving settings:", e)

    return redirect('/')

@app.route('/run-crawler', methods=['POST'])
def run_crawler():
    global crawler_thread

    if crawler_thread and crawler_thread.is_alive():
        return jsonify({"status": "already_running"})

    def runner():
        with crawler_lock:
            print("DEBUG: Runner start")
            admin_settings['last_status'] = 'running'

            crawler = KusonimeCrawler(
                base_url="https://kusonime.com/",
                max_workers=admin_settings['max_workers'],
                max_anime=admin_settings['max_anime']
            )

            t, count = crawler.crawl_anime()
            admin_settings['last_run_time'] = t

            print("DEBUG: Crawler finished, generating HTML report...")
            ok = generate_html_report()

            admin_settings['last_status'] = 'idle'

    crawler_thread = threading.Thread(target=runner, daemon=True)
    crawler_thread.start()

    return jsonify({"status": "started"})

@app.route('/status')
def status():
    running = crawler_thread.is_alive() if crawler_thread else False

    info = {
        "running": running,
        "settings": admin_settings
    }

    if os.path.exists(RESULT_FILE):
        with open(RESULT_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)

        info["results"] = {
            "crawling_time": data.get("crawling_time"),
            "anime_found": data.get("anime_found"),
            "anime_list": data.get("anime_list", [])
        }

    return jsonify(info)


@app.route('/report')
def report_redirect():
    if os.path.exists("kusonime_report.html"):
        return send_from_directory('.', 'kusonime_report.html')
    else:
        return render_template("user.html")

@app.route('/results-json')
def get_json():
    if os.path.exists(RESULT_FILE):
        return send_from_directory('.', RESULT_FILE)
    return jsonify({"error": "NO RESULTS"})

def auto_crawl():
    print("AUTO-CRAWL: START")

    try:

        if os.path.exists(RESULT_FILE):
            with open(RESULT_FILE, 'r', encoding='utf-8') as f:
                old_data = json.load(f)
            old_titles = {anime["title"] for anime in old_data.get("anime_list", [])}
        else:
            old_data = {"anime_list": []}
            old_titles = set()

        crawler = KusonimeCrawler(
            base_url="https://kusonime.com/",
            max_workers=admin_settings['max_workers'],
            max_anime=admin_settings['max_anime']
        )

        t, count = crawler.crawl_anime()
        new_list = crawler.anime_list

        filtered_new = []
        for anime in new_list:
            if anime["title"] not in old_titles:
                filtered_new.append(anime)

        print("AUTO-CRAWL: Anime baru ditemukan:", len(filtered_new))

        if not filtered_new:
            print("AUTO-CRAWL: Tidak ada anime baru.")
            return
        
        updated_list = old_data.get("anime_list", []) + filtered_new

        output = {
            "crawling_time": t,
            "anime_found": len(updated_list),
            "max_workers": admin_settings["max_workers"],
            "max_anime": admin_settings["max_anime"],
            "anime_list": updated_list,
        }

        with open(RESULT_FILE, 'w', encoding='utf-8') as f:
            json.dump(output, f, indent=2, ensure_ascii=False)

        print("AUTO-CRAWL: JSON updated")

        generate_html_report()
        print("AUTO-CRAWL: HTML updated")

    except Exception as e:
        print("AUTO-CRAWL ERROR:", e)



if __name__ == '__main__':
    scheduler = BackgroundScheduler()

    scheduler.add_job(auto_crawl, 'cron', hour=13, minute=0)
    #scheduler.add_job(auto_crawl, 'interval', seconds=30)


    scheduler.start()
    print("AUTO-CRAWL SCHEDULED at 13:00 WIB")

    try:
        app.run(debug=True, port=5000, use_reloader=False)
    except:
        scheduler.shutdown()

