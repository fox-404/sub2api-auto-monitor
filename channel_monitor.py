#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""双站渠道常驻监控：每天 08:30 到次日 01:00，每 20 分钟检查一次。

复用 channel_check.py 的检测逻辑、密钥分组匹配和通知签名，不改动主签到/抽奖脚本。
窗口外启动会立即退出；到 01:00 后自动退出。日志每天归档，只记录摘要和命中我密钥分组的异常。

用法：
  pythonw channel_monitor.py              # 常驻（计划任务用这个）
  python channel_monitor.py --once        # 单次检测，忽略运行窗口（手动验证）
  python channel_monitor.py --interval 20 # 自定义间隔分钟，默认 20
"""
import paths
import argparse
import os
import sys
import time
from datetime import datetime, time as dtime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import channel_check as cc
import route_router as rr


LOG = paths.cfg_path("channel-monitor.log")
LAST_LOG = paths.cfg_path("channel-monitor.last.log")
REPORT = os.path.join(BASE_DIR, "channel-report.md")

START = dtime(8, 30)
END = dtime(1, 0)
SITE_BY_KEY = {s["key"]: s for s in cc.SITES}


def log(msg):
    line = "{} {}\n".format(datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line)
    print(line.strip())


def archive_log_if_new_day():
    """每天第一次启动时，把旧日志末 300 行归档，run 日志从空开始。"""
    if not os.path.exists(LOG):
        return
    modified = datetime.fromtimestamp(os.path.getmtime(LOG)).date()
    if modified == datetime.now().date():
        return
    try:
        with open(LOG, encoding="utf-8") as f:
            lines = f.readlines()
        with open(LAST_LOG, "w", encoding="utf-8") as f:
            f.writelines(lines[-300:])
        with open(LOG, "w", encoding="utf-8") as f:
            f.write("")
    except OSError as exc:
        print("日志归档失败：{}".format(exc))


def in_window(now=None):
    now = now or datetime.now()
    t = now.time()
    return t >= START or t <= END


def next_slot(now=None, interval_min=20):
    """对齐到 :00 / :20 / :40 这类整点槽位，避免漂移。"""
    now = now or datetime.now()
    minute = now.minute - (now.minute % interval_min)
    nxt = now.replace(minute=minute, second=0, microsecond=0) + timedelta(minutes=interval_min)
    return (nxt - now).total_seconds(), nxt


def my_severity(result):
    groups = result.get("groups") or []
    mine = [a for a in result["anomalies"] if cc.match_group(
        a.get("group_name") or a.get("name") or "", groups, a.get("group_id"))]
    sev = "CRITICAL" if any(a["health"] in ("critical", "error") for a in mine) else ("WARNING" if mine else "OK")
    return sev, mine


def run_round(notify=True):
    data = cc.check_all()
    text = cc.render_all(data)

    parts = ["总体 {}".format(data["severity"])]
    for key, result in data["sites"].items():
        sev, mine = my_severity(result)
        parts.append("{}我的组 {}（命中 {} 条）".format(SITE_BY_KEY[key]["name"], sev, len(mine)))
    log("检测完成：" + "；".join(parts))

    for key, result in data["sites"].items():
        _, mine = my_severity(result)
        for a in mine:
            tag = "[我的分组]"
            log(cc.anomaly_line(SITE_BY_KEY[key], a, tag))

    with open(REPORT, "w", encoding="utf-8") as f:
        f.write(text + "\n")

    # 按监控成功率直接改 models.json 路由（读 data，不自己发请求）
    try:
        rr.run(data)
    except Exception as exc:
        log("路由调整失败（不影响检测）：{}".format(exc))

    if notify:
        sig = cc.signature(data)
        st = cc.load_state()
        prev = st.get("monitor_last_signature")
        if prev != sig:
            st.update(monitor_last_signature=sig, monitor_last_check=data["checked_at"])
            cc.save_state(st)
            # 首次启动只记录基线，不弹窗；从正常变异常或异常内容变化才弹窗。
            if prev is not None and data["severity"] != "OK":
                cc.toast("渠道异常：{}".format(data["severity"]), text[:1800])
    return data


def main():
    ap = argparse.ArgumentParser(description="双站渠道常驻监控（08:30–次日01:00，每20分钟）")
    ap.add_argument("--once", action="store_true", help="只检测一次，忽略运行窗口")
    ap.add_argument("--interval", type=int, default=20, help="检测间隔分钟，默认 20")
    ap.add_argument("--no-notify", action="store_true", help="关闭异常弹窗")
    args = ap.parse_args()

    accounts = cc.load_accounts()
    cc.SITE_URL = {k: accounts[k]["base_url"] for k in ("checkin", "lottery")}
    archive_log_if_new_day()

    if args.once:
        run_round(notify=not args.no_notify)
        return 0

    if not in_window():
        log("当前不在运行窗口（08:30–次日 01:00），立即退出")
        return 0

    log("渠道监控启动：08:30–次日 01:00，每 {} 分钟检测一次".format(args.interval))
    while in_window():
        try:
            run_round(notify=not args.no_notify)
        except Exception as exc:
            log("检测失败：{}".format(exc))

        wait, nxt = next_slot(interval_min=args.interval)
        if not in_window(nxt):
            log("下次检测 {} 已超出运行窗口，退出".format(nxt.strftime("%m-%d %H:%M")))
            break
        log("下次检测：{}（{:.0f} 秒后）".format(nxt.strftime("%H:%M"), wait))
        time.sleep(max(1, wait))
    log("已到运行窗口结束时间，退出")
    return 0


if __name__ == "__main__":
    sys.exit(main())
