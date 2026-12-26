# -*- coding: utf-8 -*-
import json
import re
import markdown
import os
import cgi
import urllib.request, urllib.parse, urllib.error
import time
import functools
import logging
import binascii
import datetime
import geoip2.database

from flask import Flask, render_template, request, make_response, session, Response


from ideone import Ideone

import auth
import constants
from runner import RunnerError, run_python


courses = json.load(open("courses.json"))

# Flask app
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", constants.SECRET_KEY)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "0") == "1",
)
auth.init_db()

sections = re.compile(r"Tutorial\n[=\-]+\n+(.*)\n*Tutorial Code\n[=\-]+\n+(.*)\n*Expected Output\n[=\-]+\n+(.*)\n*Solution\n[=\-]+\n*(.*)\n*", re.MULTILINE | re.DOTALL)
WIKI_WORD_PATTERN = re.compile(r'\[\[([^]|]+\|)?([^]]+)\]\]')

current_domain = os.environ.get("DEFAULT_DOMAIN", constants.LEARNPYTHON_DOMAIN)

if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "-d",
        "--domain",
        help="Default domain when running in development mode",
        default=current_domain,
        choices=list(constants.DOMAIN_DATA.keys())
    )

    parser.add_argument("-p", "--port", help="port to listen to", default=5000, type=int)
    parser.add_argument("-H", "--host", help="host", default='127.0.0.1')

    args = parser.parse_args()
    current_domain = args.domain

LANGUAGES = {
    "en": "English",
    "pl": "Polski",
    "fa": "فارسی",
    "es": "Español",
    "it": "Italiano",
    "de": "Deutsch",
    "cn": "普通话",
    "fr": "Français",
    "pt": "Português",
    "tr": "Türkçe",
    "nl": "Nederlands",
}

tutorial_data = {}


def run_code(code, language_id, language=None, stdin=""):
    """Use Ideone when configured and a local Python runner otherwise."""
    username = os.environ.get("IDEONE_USERNAME")
    password = os.environ.get("IDEONE_PASSWORD")
    runner_mode = os.environ.get("RUNNER_MODE", "auto").lower()

    if language == "python" and (runner_mode in {"local", "dev"} or not (username and password)):
        try:
            return run_python(code, stdin)
        except RunnerError as error:
            return {"output": "exception", "text": str(error)}

    if not username or not password:
        return {
            "output": "exception",
            "text": "Локальный запуск доступен для Python. Для этого языка настройте IDEONE_USERNAME и IDEONE_PASSWORD.",
        }

    try:
        ideone_api = Ideone(
            username,
            password,
            api_url="http://ronreiter.compilers.sphere-engine.com/api/1/service.wsdl",
        )
        submission = ideone_api.create_submission(
            code, language_id=language_id, std_input=stdin
        )["link"]
        while True:
            time.sleep(1)
            result = ideone_api.submission_details(submission)
            if result["status"] in [1, 3]:
                continue
            break
    except Exception:
        logging.exception("code execution service failed")
        return {"output": "exception", "text": "Сервис выполнения кода временно недоступен."}

    if result["stderr"] or result["cmpinfo"]:
        return {"output": "exception", "text": result["cmpinfo"] or result["stderr"]}
    return {"output": "text", "text": result["output"]}


def pageurl(value, language):
    if value.startswith("http"):
        return value
    else:
        return urllib.parse.quote("/%s/%s" % (language, value.replace(' ', '_')))


def _wikify_one(language, pat):
    """
    Wikifies one link.
    """
    page_title = pat.group(2)
    if pat.group(1):
        page_name = pat.group(1).rstrip('|')
    else:
        page_name = page_title

    # interwiki
    if ':' in page_name and not page_name.startswith("http"):
        parts = page_name.split(':', 2)
        if page_name == page_title:
            page_title = parts[1]

    link = "<a href='%s'>%s</a>" % (pageurl(page_name, language), page_title)
    return link


def wikify(text, language):
    text, count = WIKI_WORD_PATTERN.subn(functools.partial(_wikify_one, language), text)
    return markdown.markdown(text).strip()


def untab(text):
    lines = text.strip("\n").split("\n")
    if not all([x.startswith("    ") or x == "" for x in lines]):
        return "\n".join(lines)

    return "\n".join([x[4:] if len(x) >= 4 else "" for x in lines])


def init_tutorials():
    contributing_tutorials = wikify(open(os.path.join(os.path.dirname(__file__), "tutorials", "Contributing Tutorials.md")).read(), "en")

    for domain in os.listdir(os.path.join(os.path.dirname(__file__), "tutorials")):
        if domain.endswith(".md"):
            continue

        logging.info("loading data for domain: %s", domain)
        tutorial_data[domain] = {}
        if not os.path.isdir(os.path.join(os.path.dirname(__file__), "tutorials", domain)):
            continue

        if domain not in constants.DOMAIN_DATA:
            logging.warning("skipping domain %s beacause no domain data exists" % domain)
            continue

        for language in os.listdir(os.path.join(os.path.dirname(__file__), "tutorials", domain)):
            tutorial_data[domain][language] = {}

            tutorials_path = os.path.join(os.path.dirname(__file__), "tutorials", domain, language)
            if not os.path.isdir(tutorials_path):
                continue

            tutorials = os.listdir(tutorials_path)

            # place the index file first; tolerate a missing Welcome.md
            if "Welcome.md" in tutorials:
                tutorials.remove("Welcome.md")
                tutorials = ["Welcome.md"] + tutorials
            else:
                logging.warning("No Welcome.md for domain %s language %s", domain, language)
                tutorials.sort()
            for tutorial_file in tutorials:
                if not tutorial_file.endswith(".md"):
                    continue

                tutorial = tutorial_file[:-3]
                logging.debug("loading tutorial %s" % tutorial)

                if not tutorial in tutorial_data[domain][language]:
                    tutorial_data[domain][language][tutorial] = {}

                tutorial_dict = tutorial_data[domain][language][tutorial]

                tutorial_path = os.path.join(os.path.dirname(__file__), "tutorials", domain, language, tutorial_file)

                tutorial_dict["text"] = open(tutorial_path).read().replace("\r\n", "\n")

                # create links by looking at all lines that are not code lines
                stripped_text = "\n".join([x for x in tutorial_dict["text"].split("\n") if not x.startswith("    ")])
                links = [x[0].strip("|") if x[0] else x[1] for x in WIKI_WORD_PATTERN.findall(stripped_text)]
                tutorial_dict["links"] = [(x, pageurl(x, language)) for x in links]

                tutorial_sections = sections.findall(tutorial_dict["text"])
                if tutorial_sections:
                    text, code, output, solution = tutorial_sections[0]
                    tutorial_dict["page_title"] = tutorial
                    tutorial_dict["text"] = wikify(text, language)
                    tutorial_dict["code"] = untab(code)
                    tutorial_dict["output"] = untab(output)
                    tutorial_dict["solution"] = untab(solution)
                    tutorial_dict["is_tutorial"] = True
                else:
                    if tutorial_file != "Welcome.md":
                        logging.warning("File %s/%s/%s is not a tutorial", domain, language, tutorial_file)
                    tutorial_dict["page_title"] = ""
                    tutorial_dict["text"] = wikify(tutorial_dict["text"], language)
                    tutorial_dict["code"] = constants.DOMAIN_DATA[domain]["default_code"]
                    tutorial_dict["is_tutorial"] = False

                for link in links:
                    if not link in tutorial_data[domain][language]:
                        tutorial_data[domain][language][link] = {
                            "page_title" : link,
                            "text": contributing_tutorials,
                            "code": ""
                        }

                    if not "back_chapter" in tutorial_data[domain][language][link]:
                        tutorial_data[domain][language][link]["back_chapter"] = tutorial.replace(" ", "_")
                    elif not link.startswith("http"):
                        logging.info("Warning! duplicate links to tutorial %s from tutorial %s/%s", link, language, tutorial)

                    num_links = len(links)
                    page_index = links.index(link)
                    if page_index > 0:
                        if not "previous_chapter" in tutorial_data[domain][language][link]:
                            tutorial_data[domain][language][link]["previous_chapter"] = links[page_index - 1].replace(" ", "_")
                    if page_index < (num_links - 1):
                        if not "next_chapter" in tutorial_data[domain][language][link]:
                            tutorial_data[domain][language][link]["next_chapter"] = links[page_index + 1].replace(" ", "_")


init_tutorials()


def get_languages():
    return sorted(tutorial_data[get_host()].keys())

def get_language_names():
    arr = []
    langs = get_languages()
    for lang in langs:
        arr.append(LANGUAGES.get(lang))
    return arr

def get_host():
    if is_development_mode() or "ondigitalocean.app" in request.host:
        return current_domain

    return request.host[4:] if request.host.startswith("www.") else request.host


def is_development_mode():
    return "localhost" in request.host or "127.0.0.1" in request.host


def get_domain_data():
    data = constants.DOMAIN_DATA[get_host()]
    data["courses"] = courses.get(get_host())
    return data


def get_tutorial_data(tutorial_id, language="en"):
    return tutorial_data[get_host()][language][tutorial_id]


def get_tutorial(tutorial_id, language="en"):
    td = get_tutorial_data(tutorial_id, language)

    if not td:
        return {
            "page_title": cgi.escape(tutorial_id),
            "text": "Page not found."
        }
    else:
        return td


def error404():
    domain_data = get_domain_data()
    return make_response(render_template(
        "error404.html",
        domain_data=domain_data,
        all_data=constants.DOMAIN_DATA,
        language_code="en",
        languages=get_languages(),
        language_names=get_language_names(),
    ), 404)


# We are checking only the current domain subfolder and adding all the files to files_to_track array
# so that they can be tracked and on change of any of these files, reload the server in real time
def get_filenames_to_watch_and_reload():
    dir_to_look = "tutorials/" + current_domain
    files_to_track = []

    for dirname, dirs, files in os.walk(dir_to_look):
        for filename in files:
            filename = os.path.join(dirname, filename)
            if os.path.isfile(filename):
                files_to_track.append(filename)

    return files_to_track


@app.route("/favicon.ico")
def favicon():
    return open(os.path.join(os.path.dirname(__file__), get_domain_data()["favicon"][1:]), "rb").read()

@app.route("/ads.txt")
def ads():
    return Response(render_template("ads.txt"), mimetype='text/plain')


@app.route("/", methods=["GET", "POST"])
@app.route("/<language>/", methods=["GET", "POST"])
def default_index(language="en"):
    return index("Welcome", language)

@app.route("/about")
@app.route("/privacy")
@app.route("/tos")
def static_file():
    return make_response(render_template(
        request.path.strip("/") + ".html",
        domain_data=get_domain_data(),
        all_data=constants.DOMAIN_DATA,
        domain_data_json=json.dumps(get_domain_data()),
        language_code="en",
    ))

def json_response(data, status=200):
    response = make_response(json.dumps(data), status)
    response.headers["Content-Type"] = "application/json"
    return response


def request_json():
    return request.get_json(silent=True) or {}


@app.route("/api/auth/signup", methods=["POST"])
@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "GET":
        return json_response({"status": "ok", "endpoint": "/api/auth/signup"})
    payload = request_json()
    try:
        user = auth.create_user(str(payload.get("email", "")), str(payload.get("password", "")))
    except auth.AuthError as error:
        return json_response({"status": "error", "error": str(error)}, 400)
    session.clear()
    session["user"] = user
    return json_response({"status": "ok", "user": user}, 201)


@app.route("/api/auth/signin", methods=["POST"])
@app.route("/signin", methods=["GET", "POST"])
def signin():
    if request.method == "GET":
        return json_response({"status": "ok", "endpoint": "/api/auth/signin"})
    payload = request_json()
    user = auth.authenticate(str(payload.get("email", "")), str(payload.get("password", "")))
    if not user:
        return json_response({"status": "error", "error": "Неверный e-mail или пароль."}, 401)
    session.clear()
    session["user"] = user
    return json_response({"status": "ok", "user": user})


@app.route("/api/auth/signout", methods=["POST"])
def signout():
    session.clear()
    return json_response({"status": "ok"})


@app.route("/api/auth/me")
def auth_me():
    return json_response({"user": session.get("user")})


@app.route("/api/progress")
def api_progress():
    user = session.get("user")
    if not user:
        return json_response({"status": "error", "error": "Требуется вход в аккаунт."}, 401)
    return json_response({"status": "ok", "completed": auth.get_progress(int(user["id"]), get_host())})


@app.route("/<language>/progress")
def progress(language):
    user = session.get("user")
    completed = auth.get_progress(int(user["id"]), get_host()) if user else []
    return make_response(render_template(
        "progress.html",
        domain_data=get_domain_data(),
        all_data=constants.DOMAIN_DATA,
        user=user,
        completed=completed,
        language_code=language,
    ))

@app.route("/<title>", methods=["GET", "POST"])
@app.route("/<language>/<title>", methods=["GET", "POST"])
def index(title, language="en"):
    tutorial = title.replace("_", " ")
    try:
        current_tutorial_data = get_tutorial(tutorial, language)
    except KeyError:
        return error404()
    domain_data = get_domain_data()
    domain_data["language_code"] = language

    if request.method == "GET":
        title_suffix = "Learn %s - Free Interactive %s Tutorial" % (domain_data["language_uppercase"], domain_data["language_uppercase"])
        html_title = "%s - %s" % (title.replace("_", " "), title_suffix) if title != "Welcome" else title_suffix

        if not "uid" in session:
            session["uid"] = binascii.b2a_hex(os.urandom(16))

        uid = session["uid"]

        try:
            site_links = tutorial_data[get_host()][language]["Welcome"]["links"]
        except Exception as e:
            site_links = []
            logging.error("cant get site links for %s %s" % (get_host(), language))

        print(request.host)

        # https://ipinfo.io/1.2.3.4/json - country = DE
        # check if user is German
        xff = request.headers.get("X-Forwarded-For")
        if xff and "," in xff:
            ip = xff.split(",")[0]
        else:
            ip = request.remote_addr

        try:
            with geoip2.database.Reader('GeoLite2-Country.mmdb') as reader:
                response = reader.country(ip)
        except Exception as e:
            logging.exception('error looking up IP %s' % ip)
            response = None
        is_german_user = response and response.country.iso_code == 'DE'

        if domain_data.get("is_browser_model"):
            template_name = "index-vibecoding.html"
        elif language == "en" and domain_data["language"] == "python":
            template_name = "index-python.html"
        else:
            template_name = "index.html"

        return make_response(render_template(
            template_name,
            tutorial_page=tutorial != "Welcome",
            domain_data=domain_data,
            all_data=constants.DOMAIN_DATA,
            site_tutorial_links=site_links,
            tutorial_data=current_tutorial_data,
            tutorial_data_json=json.dumps(current_tutorial_data),
            domain_data_json=json.dumps(domain_data),
            html_title=html_title,
            language_code=language,
            languages=get_languages(),
            language_names=get_language_names(),
            uid=uid,
            env="dev" if request.host == "localhost:5000" else "prod",
            is_german_user=is_german_user,
            **current_tutorial_data
        ))

    # POST method handling
    if request.content_length and request.content_length > 40_000:
        return json_response({"output": "exception", "text": "Код слишком длинный."}, 413)
    payload = request_json()
    code = payload.get("code")
    if not isinstance(code, str):
        return json_response({"output": "exception", "text": "Поле code обязательно."}, 400)
    data = run_code(
        code,
        domain_data.get("language_id"),
        domain_data.get("language"),
        str(payload.get("stdin", "")),
    )
    expected = str(current_tutorial_data.get("output", "")).strip()
    actual = str(data.get("text", "")).strip()
    data["solved"] = bool(expected and expected == actual)
    if data["solved"] and session.get("user"):
        user = session["user"]
        auth.mark_completed(int(user["id"]), get_host(), language, tutorial)
    return json_response(data)


@app.route("/sitemap.xml")
def sitemap_index():
    languages = tutorial_data[get_host()].keys()
    response = make_response(render_template("sitemap_index.xml", languages=languages))
    response.headers['Content-Type'] = 'application/xml'
    return response


@app.route("/sitemap_<language>.xml")
def sitemap(language):
    try:
        titles = tutorial_data[get_host()][language].keys()
    except KeyError:
        return error404()

    # use today as lastmod to make sure the most recent version is always indexed
    lastmod = datetime.datetime.utcnow().date()
    response = make_response(render_template("sitemap.xml", titles=titles, lastmod=lastmod, language=language))
    response.headers['Content-Type'] = 'application/xml'
    return response


@app.route("/robots.txt")
def robots():
    return make_response("User-agent: *\nAllow: /")

if __name__ == "__main__":
    logging.info("listening on port %s", args.port)

    # The extra_files attribute enables us to provide file names which need to be tracked on change, trigger server reload
    app.run(debug=True, port=args.port, host=args.host, extra_files=get_filenames_to_watch_and_reload())
