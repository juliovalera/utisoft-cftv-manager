"""Teste opcional com Playwright e Chrome. Simula as gravações e intercepta downloads."""
import json
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

STATIC = Path(__file__).resolve().parents[1] / "app" / "static"
VERSION = json.loads((STATIC.parents[1] / "version.json").read_text())["version"]
ROWS = [dict(id=str(i), camera=1, inicio=f"2026-12-21 05:{i:02}:00",
             fim=f"2026-12-21 05:{i:02}:15", tipo="Movimento") for i in range(12)]


def check_grid(page):
    # Verifica a área de cada linha entre as bordas dos cartões, descontando os espaços.
    assert page.evaluate("""() => {
      const grid = document.querySelector("#grid"), box = grid.getBoundingClientRect();
      const gap = parseFloat(getComputedStyle(grid).gap);
      const cards = [...grid.querySelectorAll("article:not([hidden])")].map(c => c.getBoundingClientRect());
      const area = cards.reduce((sum, c) => sum + (c.width + gap)*(c.height + gap), 0);
      return cards.every(c => c.width > 0 && c.height > 0 && c.right <= box.right+1 &&
        c.bottom <= box.bottom+1 && c.left >= box.left-1 && c.top >= box.top-1) &&
        Math.abs(area - (box.width+gap)*(box.height+gap)) < box.width;
    }""")


def run(page):
    errors = []
    requests = []
    active = None
    polls = 0

    def route(request):
        nonlocal active, polls
        path = urlsplit(request.request.url).path
        if path == "/":
            template = (STATIC / "index.html").read_text(encoding="utf-8")
            help_text = (STATIC / "help.html").read_text(encoding="utf-8")
            html = template.replace("{{HELP}}", help_text).replace("{{VERSION}}", VERSION)
            return request.fulfill(body=html, content_type="text/html")
        if path.startswith("/static/"):
            return request.fulfill(path=STATIC / path.removeprefix("/static/"))
        if path == "/api/cameras":
            return request.fulfill(json={str(n): {"estado": "pendente"} for n in range(1, 33)})
        if path == "/api/dvr/configuracao":
            return request.fulfill(json={"ip": "10.20.30.40", "port": 8554, "dvrip": 34568})
        if path == "/api/gravacoes/buscar":
            return request.fulfill(json=ROWS)
        if not path.startswith("/api/gravacoes/"):
            return request.abort()
        key = request.request.post_data_json["id"]
        if path.endswith("/recuperar"):
            assert active is None
            active, polls = key, 0
            requests.append(key)
            return request.fulfill(json={"id": key})
        assert key == active
        if path.endswith("/status"):
            polls += 1
            if key == "2":
                return request.fulfill(json={"estado":"erro","mensagem":"Falha simulada"})
            return request.fulfill(json=dict(estado="pronto" if polls > 1 else "recebendo",
                                             total=100, bytes=40, velocidade=12))
        if path.endswith("/video"):
            return request.fulfill(content_type="video/mp4", body=b"synthetic")
        assert path.endswith("/cancelar")
        active = None
        request.fulfill(json={})

    page.route("**/*", route)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.add_init_script("""window.files = [];
        document.addEventListener("click", event => {
          if (event.target.id === "export") {
            event.preventDefault();
            window.files.push(event.target.download);
          }
        }, true);""")
    page.goto("http://127.0.0.1:8787/")
    card = page.locator("#grid article").first
    page.click("#onlyCameras")
    fullscreen = "document.fullscreenElement === document.documentElement"
    page.wait_for_function(fullscreen)
    expect(page.locator("header, main section, footer").first).to_be_hidden()
    card.dblclick()
    expect(page.locator(".zoom")).to_have_count(1)
    card.dblclick()
    expect(page.locator(".zoom")).to_have_count(0)
    assert page.evaluate(fullscreen)
    page.evaluate("document.exitFullscreen()")
    expect(page.locator("footer")).to_be_visible()
    card.dblclick()
    page.wait_for_function("document.fullscreenElement?.classList.contains('zoom')")
    card.dblclick()
    page.wait_for_function("!document.fullscreenElement && !document.querySelector('.zoom')")
    expect(page.locator("footer")).to_be_visible()
    page.evaluate("() => { document.documentElement.requestFullscreen = () => Promise.reject(new Error()) }")
    page.click("#onlyCameras")
    expect(page.locator("footer")).to_be_hidden()
    page.evaluate("delete document.documentElement.requestFullscreen")
    page.keyboard.press("Escape")
    expect(page.locator("footer")).to_be_visible()
    card.evaluate("c => c.requestFullscreen = () => Promise.reject(new Error())")
    card.dblclick()
    expect(page.locator(".zoom")).to_have_count(1)
    page.keyboard.press("Escape")
    expect(page.locator(".zoom")).to_have_count(0)
    card.evaluate("c => delete c.requestFullscreen")
    page.click("#onlyCameras")
    page.wait_for_function(fullscreen)
    page.click("#showMenus")
    page.wait_for_function("!document.fullscreenElement")
    expect(page.locator("footer")).to_be_visible()
    for width in (1366, 360):
        page.set_viewport_size({"width": width, "height": 760})
        page.click("#systemButton")
        expect(page.locator("#system")).to_be_visible()
        assert page.locator("#system").evaluate("d => d.scrollWidth <= d.clientWidth")
        expect(page.locator("#cameraCount")).to_have_value("8")
        for total in (1, 2, 4, 9, 16, 32, 8):
            page.select_option("#cameraCount", str(total))
            page.click("#saveSystem")
            if total == 32:
                page.reload()
                assert not errors, errors
            expect(page.locator("#grid article:visible")).to_have_count(total)
            expect(page.locator("#channel option")).to_have_count(total)
            expect(page.locator("#channel option").last).to_have_text(f"CAM{total:02d}")
            assert page.evaluate("document.body.scrollWidth <= innerWidth")
            if width > 900:
                check_grid(page)
            if total > 1:
                page.select_option("#spotlight", str(total))
                featured = page.locator("#grid .featured")
                expect(featured.locator("strong")).to_have_text(f"CAM{total:02d}")
                if width > 900:
                    check_grid(page)
                    assert featured.evaluate("""c => c.offsetWidth*c.offsetHeight >
                        document.querySelector("#grid article").offsetWidth*document.querySelector("#grid article").offsetHeight""")
                featured.locator(".star").click()
                expect(page.locator("#spotlight")).to_have_value("0")
            if total == 32 and width > 900:
                page.locator("nav button[value='9']").click()
                for _ in range(3):
                    page.click("#next")
                check_grid(page)
                page.select_option("#spotlight", "32")
                check_grid(page)
                page.reload()
                assert not errors, errors
                expect(page.locator("#spotlight")).to_have_value("32")
                page.select_option("#spotlight", "0")
            if total == 32:
                page.locator("nav button[value='16']").click()
                page.click("#next")
                expect(page.locator("#range")).to_have_text("Câmeras 17 a 32 de 32")
                expect(page.locator("#grid article:visible strong").last).to_have_text("CAM32")
                page.locator("nav button[value='1']").click()
                expect(page.locator("#grid article:visible strong")).to_have_text("CAM17")
            page.click("#systemButton")
        page.check("#preferences [name=protect]")
        page.check("#preferences [name=live]")
        page.select_option("#idle", "60")
        page.click("#saveSystem")
        page.reload()
        page.click("#systemButton")
        expect(page.locator("#preferences [name=protect]")).to_be_checked()
        expect(page.locator("#preferences [name=live]")).to_be_checked()
        expect(page.locator("#idle")).to_have_value("60")
        page.click("#defaults")
        expect(page.locator("#idle")).to_have_value("20")
        page.click("#closeSystem")
        page.click("#systemButton")
        expect(page.locator("#idle")).to_have_value("60")
        page.click("#defaults")
        page.click("#saveSystem")
        page.get_by_role("button", name="Ajuda").click()
        help_dialog = page.locator("#help")
        expect(help_dialog).to_be_visible()
        expect(help_dialog.locator("small")).to_contain_text(VERSION)
        search = page.locator("#helpSearch")
        expect(search).to_be_focused()
        search.fill("gravacoes horario")
        expect(page.locator("details[open]").filter(has_text="meia-noite").first).to_be_visible()
        search.fill("inexistente123")
        expect(page.locator("#helpCount")).to_contain_text("Nenhum tópico")
        search.fill("")
        expect(page.locator("#topics details:visible")).to_have_count(12)
        assert help_dialog.evaluate("d => d.scrollWidth <= d.clientWidth")
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        if width == 360:
            search.fill("latencia")
            page.keyboard.press("Escape")
        else:
            help_dialog.get_by_role("button", name="Fechar ×").click()
        expect(help_dialog).to_be_hidden()
        page.get_by_role("button", name="Sobre").click()
        about = page.locator("#about")
        expect(about).to_be_visible()
        expect(about.locator("#version")).to_have_text(VERSION)
        expect(about.locator("#developer")).to_have_text("Júlio César Valera")
        expect(about.get_by_role("heading", name="À minha esposa, Giselle")).to_be_visible()
        expect(about.locator(".dedication p")).to_contain_text("Obrigado por acreditar em mim")
        expect(about.get_by_text("Professor de matemática, programação e robótica")).to_be_visible()
        email = about.get_by_role("link", name="julio@projetos.tec.br")
        expect(email).to_have_attribute("href", "mailto:julio@projetos.tec.br")
        assert about.evaluate("d => d.scrollWidth <= d.clientWidth")
        if width == 360:
            page.keyboard.press("Escape")
        else:
            about.get_by_role("button", name="Fechar").click()
        expect(about).to_be_hidden()
    page.set_viewport_size({"width": 1366, "height": 760})
    page.click("#settings")
    expect(page.locator("#setup")).to_be_visible()
    for name, value in {"ip":"10.20.30.40","port":"8554","dvrip":"34568","user":"","password":""}.items():
        expect(page.locator(f"#setup [name={name}]")).to_have_value(value)
    page.select_option("#setup [name=connection]", "ddns")
    expect(page.locator("#ddnsHint")).to_be_visible()
    host = page.locator("#setup [name=ip]")
    expect(host).to_have_value("")
    host.fill("minha-camera.exemplo.com")
    page.select_option("#setup [name=connection]", "local")
    expect(host).to_have_value("10.20.30.40")
    page.select_option("#setup [name=connection]", "ddns")
    expect(host).to_have_value("minha-camera.exemplo.com")
    page.fill("#setup [name=user]", "teste")
    host.fill("https://minha-camera.exemplo.com")
    page.click("#test")
    expect(page.locator("#feedback")).to_contain_text("apenas o domínio")
    page.click("#cancel")
    page.click("#history")
    page.click("#search")
    page.check("#selectPage")
    expect(page.locator("#selectedCount")).to_have_text("10 selecionados")
    page.click("#clearSelection")
    page.click("#forward")
    page.locator(".record input").last.check()
    page.click("#back")
    page.locator(".record input").nth(2).check()
    page.locator(".record input").first.check()
    page.click("#downloadSelected")
    page.click("#pauseQueue")
    expect(page.locator("#pauseQueue")).to_have_text("Retomar fila")
    assert requests == ["0"]
    expect(page.get_by_text("Assistir", exact=True).first).to_be_enabled()
    page.click("#pauseQueue")
    expect(page.locator("#queueStatus")).to_contain_text("Fila finalizada")
    assert requests == ["0", "2", "11"]
    assert page.evaluate("window.files") == ["CAM01_2026-12-21_05-00-00.mp4",
                                              "CAM01_2026-12-21_05-11-00.mp4"]
    expect(page.locator("#selectedCount")).to_have_text("1 selecionado")
    expect(page.locator(".failed")).to_contain_text("Falha simulada")
    page.check("#selectPage")
    page.click("#downloadSelected")
    page.click("#stopQueue")
    expect(page.locator("#queueStatus")).to_contain_text("Fila cancelada")
    page.wait_for_timeout(950)
    assert active is None and len(requests) == 4
    assert len(page.evaluate("window.files")) == 2
    page.set_viewport_size({"width":360, "height":720})
    assert page.locator("#archive").evaluate("d => d.scrollWidth <= d.clientWidth")
    page.fill("#from", "05:00")
    expect(page.locator("#batch")).to_be_hidden()
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as browser_api:
        browser = browser_api.chromium.launch(channel="chrome")
        run(browser.new_page(service_workers="block"))
        browser.close()
        print("Fila verificada no Chrome")
