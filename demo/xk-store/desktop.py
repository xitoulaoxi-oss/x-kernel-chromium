"""Native GTK storefront for the x-kernel Niri desktop."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import socket
import subprocess
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

from apt_catalog import lookup_public
from official import cards, curated, keywords
import public_catalog
from repository_catalog import Repository, lookup as lookup_repositories
from store import (download_evidence, host_install, host_store_settings, install_catalog, install_label, install_selection,
                   installed_approvals, installed_versions, locked_app, uninstall)


def host_store_request(command, value):
    settings = host_store_settings()
    if "xk.store_port" not in settings:
        return None
    with socket.create_connection(("10.0.2.2", int(settings["xk.store_port"])), timeout=12) as connection:
        request = f"{command} {settings['xk.store_token']} {value}\n"
        connection.sendall(request.encode("ascii"))
        with connection.makefile("rb") as stream:
            reply = json.loads(stream.readline(16 * 1024))
    if not reply.get("ok"):
        raise OSError(reply.get("message", "宿主机未接受请求"))
    return reply


def search_repositories(query):
    try:
        encoded = base64.urlsafe_b64encode(query.encode()).decode()
        reply = host_store_request("STORE_SEARCH", encoded)
        if reply is not None:
            return [Repository(row["platform"], row["name"]) for row in reply["rows"]], reply["issues"]
        if Path("/usr/local/bin/xk-chromium-demo").exists() and os.environ.get("XK_STORE_ONLINE") != "1":
            return [], ["当前会话需通过宿主机查询 GitHub 和 Gitee。"]
        return lookup_repositories(query)
    except (OSError, ValueError, KeyError) as error:
        return [], ["GitHub / Gitee 查询失败 · " + str(error)]


def show(bundle, key, destination):
    GLib.set_prgname("xk-store")
    window = Gtk.Window(title="x-kernel 应用商店")
    window.set_wmclass("xk-store", "xk-store")
    window.set_default_size(860, 600)
    window.connect("destroy", Gtk.main_quit)
    window.set_name("store")
    css = Gtk.CssProvider()
    css.load_from_data(b"""
        #store {background:#122028;color:#e8f1fc;}
        #title {font-size:29px;font-weight:bold;}
        #subtitle, #proof {color:#aec4d7;}
        #card {padding:18px;background:#1c3039;border:1px solid #36505a;border-radius:12px;}
        #app-title {font-size:19px;font-weight:bold;}
        #version {color:#92efd1;}
        button.install {background:#92efd1;color:#112a27;border-radius:8px;padding:7px 16px;}
        button.install:disabled {background:#30434e;color:#d3deea;}
        button.link {color:#91e5d9;}
        button.official {background:#24484b;border:1px solid #70cbb8;border-radius:7px;color:#b4ffec;}
        #status {color:#c5f3e4;}
    """)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css,
                                            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    window.add(scroll)
    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    content.set_border_width(24)
    scroll.add(content)

    def label(value, name=None):
        widget = Gtk.Label(label=value, xalign=0)
        widget.set_line_wrap(True)
        if name:
            widget.set_name(name)
        return widget

    content.pack_start(label("x-kernel 应用商店", "title"), False, False, 0)
    controls = Gtk.Box(spacing=12)
    content.pack_start(controls, False, False, 0)
    search = Gtk.SearchEntry(placeholder_text="搜索应用或发布者")
    search.set_max_length(100)
    controls.pack_start(search, True, True, 0)
    manage_button = Gtk.Button(label="已安装")
    controls.pack_end(manage_button, False, False, 0)
    lookup_button = Gtk.Button(label=public_catalog.SEARCH_LABEL)
    lookup_button.set_tooltip_text("将当前关键词发送给 Flathub、GitHub 和 Gitee")
    lookup_button.set_sensitive(False)
    controls.pack_end(lookup_button, False, False, 0)
    controls.pack_end(Gtk.LinkButton(uri=public_catalog.DIRECTORY, label="完整目录 ↗"), False, False, 0)
    vendor_cards = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    content.pack_start(vendor_cards, False, False, 0)
    public_results = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
    content.pack_start(public_results, False, False, 0)
    catalog_cards = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    content.pack_start(catalog_cards, False, False, 0)
    status = label("", "status")
    status.set_selectable(True)
    content.pack_start(status, False, False, 0)
    content.reorder_child(status, content.get_children().index(controls) + 1)
    install_buttons = {}
    uninstalled_details = {}
    host_ready = set()
    linked = "xk.store_port" in host_store_settings()

    def show_official_link(uri, reason, title):
        dialog = Gtk.MessageDialog(transient_for=window, modal=True, message_type=Gtk.MessageType.INFO,
                                   text=title + "链接")
        dialog.format_secondary_text(reason + "\n\n" + uri)
        dialog.add_button("关闭", Gtk.ResponseType.CLOSE)
        dialog.add_button("复制链接", Gtk.ResponseType.OK)
        if dialog.run() == Gtk.ResponseType.OK:
            Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(uri, -1)
            status.set_text("已复制链接")
        dialog.destroy()
        return False

    def open_official(button, app_id, uri, command="STORE_SITE"):
        title = "官网" if command == "STORE_SITE" else "Release"
        button.set_sensitive(False)
        status.set_text(f"正在打开 {title}…")

        def finish(message, copy_link=False):
            button.set_sensitive(True)
            status.set_text(message)
            if copy_link:
                show_official_link(uri, message, title)
            return False

        def open_default():
            try:
                if not Gtk.show_uri_on_window(window, uri, Gtk.get_current_event_time()):
                    raise OSError("浏览器没有接收链接")
            except (GLib.Error, OSError) as error:
                finish("无法打开浏览器 · " + str(error), True)
            else:
                finish("已交给浏览器打开")
            return False

        def worker():
            try:
                if host_store_request(command, app_id):
                    GLib.idle_add(finish, f"请在宿主机确认打开 {title}")
                elif os.environ.get("XK_STORE_ONLINE") == "1":
                    browser = subprocess.Popen(["/usr/bin/chromium", "--ozone-platform=wayland",
                                                "--user-data-dir=" + str(destination.parent / "browser"),
                                                "--no-first-run", "--disable-dev-shm-usage", "--", uri])
                    try:
                        exit_code = browser.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        exit_code = 0
                    if exit_code:
                        raise OSError(f"浏览器退出，状态码 {exit_code}")
                    GLib.idle_add(finish, f"已在客机浏览器打开 {title}")
                elif Path("/usr/local/bin/xk-chromium-demo").exists():
                    GLib.idle_add(finish, "当前客机使用离线网络，可复制链接到宿主机浏览器", True)
                else:
                    GLib.idle_add(open_default)
            except (OSError, ValueError, KeyError) as error:
                GLib.idle_add(finish, f"未能打开 {title} · " + str(error), True)

        threading.Thread(target=worker, daemon=True).start()
        return True

    def refresh_install_button(app_id, installed):
        if app_id in install_buttons:
            button = install_buttons[app_id]
            app = apps.get(app_id)
            if app and (app_id, app["version"]) in installed:
                button.set_label("启动")
            elif app_id in local_apps or app_id in host_ready:
                button.set_label(install_label(app or {}, app_id in vendors))
            else:
                button.set_label("暂无兼容附件")

    def install_clicked(button, app_id):
        if button.get_label() == "启动":
            try:
                app = apps[app_id]
                environment = os.environ.copy()
                bundled_libraries = Path(__file__).with_name("runtime") / app_id
                if bundled_libraries.is_dir():
                    previous = environment.get("LD_LIBRARY_PATH")
                    environment["LD_LIBRARY_PATH"] = str(bundled_libraries) + (":" + previous if previous else "")
                with locked_app(destination, app_id, shared=True) as (app_dir, _):
                    binary = app_dir / app["version"] / app["entry"]
                    command = [str(binary)]
                    if app_id == "qq":
                        command.append("--ozone-platform=wayland")
                    subprocess.Popen(command, cwd=binary.parent, env=environment)
            except (OSError, ValueError, KeyError) as error:
                status.set_text("启动失败 · " + str(error))
            return
        button.set_sensitive(False)
        button.set_label("处理中…")
        status.set_text("正在取得 ARM64 安装包并校验来源、版本和 SHA-256…")

        def finish(result=None, error=None):
            if error is not None:
                refresh_install_button(app_id, installed_versions(destination))
                button.set_sensitive(True)
                status.set_text("安装失败 · " + str(error))
            else:
                app, binary = result
                apps[app_id] = app
                button.set_label("启动")
                button.set_sensitive(True)
                if app_id in uninstalled_details:
                    proof = "扫描与离线试运行通过" if app.get("review") else "官网包校验通过"
                    uninstalled_details[app_id].set_text(f"ARM64 · {app['version']} · {proof}")
                status.set_text(f"已安装 {app['title']} · {binary}")
            return False

        def install():
            try:
                result = (host_install(app_id, key, destination) if app_id not in local_apps
                          else install_selection(app_id, bundle, key, destination))
            except Exception as error:
                GLib.idle_add(finish, None, error)
            else:
                GLib.idle_add(finish, result)

        threading.Thread(target=install, daemon=True).start()

    def manage_installed(_button):
        dialog = Gtk.Dialog(title="已安装的应用", transient_for=window, modal=True)
        dialog.set_default_size(480, 300)
        close = dialog.add_button("关闭", Gtk.ResponseType.CLOSE)
        body = dialog.get_content_area()
        body.set_border_width(14)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        body.pack_start(scroller, True, True, 0)
        listing = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        scroller.add(listing)
        message = label("")
        body.pack_start(message, False, False, 8)

        def refresh():
            for child in listing.get_children():
                child.destroy()
            try:
                installed = installed_versions(destination)
            except OSError as error:
                message.set_text("读取已安装应用失败 · " + str(error))
                return
            for app_id, version in installed:
                title = apps.get(app_id, vendors.get(app_id, {})).get("title", app_id)
                row = Gtk.Box(spacing=10)
                row.pack_start(label(f"{title} · {version}"), True, True, 0)
                remove = Gtk.Button(label="卸载")
                remove.get_style_context().add_class("destructive-action")
                remove.connect("clicked", remove_clicked, app_id, version, title)
                row.pack_end(remove, False, False, 0)
                listing.pack_start(row, False, False, 0)
            if not installed:
                listing.pack_start(label("还没有通过商店安装的应用"), False, False, 0)
            listing.show_all()
            return installed

        def remove_clicked(_button, app_id, version, title):
            confirm = Gtk.MessageDialog(
                transient_for=dialog, modal=True, message_type=Gtk.MessageType.QUESTION,
                text=f"卸载 {title} {version}？")
            confirm.format_secondary_text("将删除这个版本的程序文件，保留应用的个人设置和数据。")
            confirm.add_button("取消", Gtk.ResponseType.CANCEL)
            confirm.add_button("卸载", Gtk.ResponseType.OK).get_style_context().add_class("destructive-action")
            confirm.set_default_response(Gtk.ResponseType.CANCEL)
            response = confirm.run()
            confirm.destroy()
            if response != Gtk.ResponseType.OK:
                return
            listing.set_sensitive(False)
            close.set_sensitive(False)
            message.set_text("正在卸载…")

            def done(error):
                installed = refresh()
                if installed is not None:
                    refresh_install_button(app_id, installed)
                if error:
                    message.set_text("卸载失败 · " + str(error))
                else:
                    message.set_text(f"已卸载 {title} {version}")
                close.set_sensitive(True)
                listing.set_sensitive(True)

            def remove_worker():
                try:
                    uninstall(destination, app_id, version)
                except (OSError, ValueError) as error:
                    GLib.idle_add(done, error)
                else:
                    GLib.idle_add(done, None)

            threading.Thread(target=remove_worker, daemon=True).start()

        dialog.connect("delete-event", lambda *_args: not close.get_sensitive())
        dialog.connect("response", lambda widget, _response: widget.destroy() if close.get_sensitive() else None)
        refresh()
        dialog.show_all()

    manage_button.connect("clicked", manage_installed)
    local_apps, vendors = {}, {}
    try:
        vendors = curated()
    except Exception as error:
        status.set_text("官网目录不可用 · " + str(error))
    try:
        local_apps = install_catalog(bundle, key)
    except (OSError, ValueError, KeyError) as error:
        if not linked:
            status.set_text("安装目录不可用 · " + str(error))
    try:
        installed = installed_versions(destination)
    except OSError as error:
        installed = []
        status.set_text("读取已安装应用失败 · " + str(error))
    apps = {**local_apps, **installed_approvals(destination, key, installed)}
    visible_cards = []
    for app in cards(apps, vendors).values():
        vendor = vendors.get(app["id"])
        section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
        section.set_name("card")
        (vendor_cards if vendor else catalog_cards).pack_start(section, False, False, 0)
        top = Gtk.Box(spacing=12)
        section.pack_start(top, False, False, 0)
        if vendor:
            try:
                icon = vendor.get("icon")
                image = (Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(
                    str(Path(__file__).with_name("icons") / icon), 40, 40, True)) if icon
                    else Gtk.Image.new_from_icon_name(vendor["theme_icon"], Gtk.IconSize.DIALOG))
            except GLib.Error:
                image = Gtk.Image.new_from_icon_name(vendor["theme_icon"], Gtk.IconSize.DIALOG)
            top.pack_start(image, False, False, 0)
        top.pack_start(label(app["title"], "app-title"), True, True, 0)
        button = Gtk.Button()
        button.get_style_context().add_class("install")
        if vendor:
            homepage = Gtk.LinkButton(uri=vendor["homepage"], label="官网 ↗")
            homepage.connect("activate-link", open_official, app["id"], vendor["homepage"])
            homepage.get_style_context().add_class("official")
            top.pack_end(homepage, False, False, 0)
        top.pack_end(button, False, False, 0)
        button.connect("clicked", install_clicked, app["id"])
        install_buttons[app["id"]] = button
        refresh_install_button(app["id"], installed)
        if app["id"] in apps:
            section.pack_start(label(f"ARM64 · {app['version']}", "version"), False, False, 0)
            record = app.get("review")
            proof = (f"{record['scan_engine']} 病毒扫描通过 · KVM 试运行通过\n"
                     f"x-kernel 内核 {record['kernel_sha256'][:12]}" if record else
                     download_evidence(app))
            section.pack_start(label(proof, "proof"), False, False, 0)
        else:
            button.set_sensitive(False)
            detail = "暂无可验证的 Linux ARM64 附件"
            uninstalled_details[app["id"]] = label(detail, "proof")
            section.pack_start(uninstalled_details[app["id"]], False, False, 0)
        section.pack_start(label(app["description"]), False, False, 0)
        visible_cards.append((keywords(app, vendor), section))

    def clear_public_results():
        for widget in public_results.get_children():
            widget.destroy()

    lookup_running = False

    def render_public_results(query, found, issues):
        nonlocal lookup_running
        lookup_running = False
        lookup_button.set_sensitive(len(search.get_text().strip()) >= 2)
        if query != search.get_text().strip():
            return
        clear_public_results()
        for message in issues:
            public_results.pack_start(label(message, "proof"), False, False, 0)
        for app in found:
            row = Gtk.Box(spacing=12)
            row.set_name("card")
            public_results.pack_start(row, False, False, 0)
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            text.pack_start(label(app.name, "app-title"), False, False, 0)
            text.pack_start(label(f"{app.evidence} · 安装包需经 XK 审核", "proof"), False, False, 0)
            row.pack_start(text, True, True, 0)
            links = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            if app.website:
                links.pack_start(Gtk.LinkButton(uri=app.website, label="已验证官网 ↗"), False, False, 0)
            listing = Gtk.LinkButton(uri=app.listing, label=app.link_label)
            if isinstance(app, Repository):
                listing.connect("activate-link", open_official, app.ref, app.listing, "STORE_REPO")
            links.pack_start(listing, False, False, 0)
            row.pack_end(links, False, False, 0)
        public_results.show_all()

    def lookup_clicked(button):
        nonlocal lookup_running
        query = search.get_text().strip()
        lookup_running = True
        button.set_sensitive(False)
        clear_public_results()
        checking = label("正在查询公开目录…", "proof")
        public_results.pack_start(checking, False, False, 0)
        checking.show()

        def worker():
            with ThreadPoolExecutor(max_workers=2) as pool:
                projects = pool.submit(search_repositories, query)
                found, issues = lookup_public(query)
                repositories, source_issues = projects.result()
            if repositories and issues == [public_catalog.NO_RESULTS]:
                issues = []
            GLib.idle_add(render_public_results, query, found + repositories, issues + source_issues)

        threading.Thread(target=worker, daemon=True).start()

    def filter_cards(entry):
        query = entry.get_text().strip().casefold()
        clear_public_results()
        lookup_button.set_sensitive(len(query) >= 2 and not lookup_running)
        for keywords, section in visible_cards:
            section.set_visible(query in keywords)

    search.connect("changed", filter_cards)
    lookup_button.connect("clicked", lookup_clicked)

    def load_host_ready():
        try:
            reply = host_store_request("STORE_READY", "-")
        except (OSError, ValueError, KeyError):
            return

        def update():
            host_ready.update(app_id for app_id in reply["apps"] if app_id in vendors)
            for app_id in uninstalled_details.keys() & host_ready:
                button = install_buttons[app_id]
                if button.get_label() == "暂无兼容附件":
                    refresh_install_button(app_id, installed)
                    button.set_sensitive(True)
                    uninstalled_details[app_id].set_text("已有通过审核的 ARM64 安装包")
            return False

        GLib.idle_add(update)

    window.show_all()
    if linked:
        threading.Thread(target=load_host_ready, daemon=True).start()
    Gtk.main()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--trusted-key", type=Path, required=True)
    parser.add_argument("--destination", type=Path, default=Path.home() / ".local/share/xk-store/apps")
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("以普通用户运行商店")
    show(args.bundle, args.trusted_key, args.destination)


if __name__ == "__main__":
    main()
