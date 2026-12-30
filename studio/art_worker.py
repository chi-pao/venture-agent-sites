# -*- coding: utf-8 -*-
"""ノボログ：パソコンの「絵を作る係」と「Threads の見張り」（Windows のタスクが1時間ごとに呼ぶ）。

頼まれた手順：ops/sns/noborog/PC_ART_TASK.md（クラウドの Claude が書いた、2026-12-04）。

1回の流れ:
  1. 予約をクラウドと合わせる（threads.py sync）
  2. 見張り：予定の時間を20分すぎても出ていない「承認済み」があれば、絵を先に用意して、
     クラウドの投稿（GitHub の noborog-threads.yml）をもう一度動かす。出すのはクラウドだけ（二重に出さない）
  3. 絵を作る：「承認済み」で写真カードがまだない物を、日付の早い順に作る
     （商品と写真がある物は紹介動画も作る。baby がある物は「赤ちゃんのぼる」の1枚絵）
  4. 公開場所に置き（threads_media.upload）、もう一度合わせる

守ること:
  - Threads の承認（pick・approve）はしない。投稿もしない（クラウドの仕組みを動かすだけ）。
  - 楽天の商品写真には何も重ねない（AI の絵には見本として見せるだけ）。
  - 1つ失敗しても、その投稿だけ飛ばして記録し、ほかは続ける。同じ物は2回まで試す。

使い方:
  py art_worker.py           1回分を動かす
  py art_worker.py --dry     何をするかだけ見せる（作らない・動かさない）
  py art_worker.py --kick    すぐ出す見張りだけ（5分ごとの Windows タスク NoborogThreadsKick が呼ぶ。絵は作らない）
                             2026-12-19：GitHub の15分ごとの予定が何時間も遅れる（04:40 の次が 08:09）ので、
                             出す時間が来た「承認済み」があれば、すぐクラウドの投稿を動かす。同じ物は10分あけて3回まで。
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import threads as T  # noqa: E402
import threads_media as M  # noqa: E402

LOG = T.DATA / "art_worker.log"
LOCK = T.DATA / "art_worker.lock"
STATE = T.DATA / "art_worker_state.json"
REPO = "chi-pao/venture-agent-sites"
LATE = timedelta(minutes=20)       # これだけすぎても出ていなければ、見張りが動く
EXPIRE = timedelta(hours=3)        # threads.py は3時間すぎた物を出さない
WORK_LIMIT = timedelta(minutes=50)  # 1回で作り始めてよい時間（次の回と重ならないように）
TRIES = 2

FACES = {
    "happy": "a big happy smile, sparkling eyes",
    "surprised": "a surprised face, round eyes and open mouth",
    "tired": "a sleepy, tired face with half-closed eyes",
    "curious": "a curious face, leaning forward",
    "proud": "a proud little smile",
    "sad": "a slightly sad pout",
}


def log(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(st):
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def refresh_deals(now):
    """ROOM の物のお得（ポイントアップ）を1日1回読み直す。room_post.py がお得な物を先に載せるのに使う。
    2026-12-28：毎朝の案づくりを週1回にしたので、ここで続ける。ページを読むだけで、投稿は動かさない。"""
    f = T.DATA / "deals_room.json"
    if f.exists() and now.timestamp() - f.stat().st_mtime < 20 * 3600:
        return
    try:
        subprocess.Popen([sys.executable, str(HERE / "deals.py"), "room"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        log("ROOM の物のお得を読み直し始めました")
    except Exception as e:
        log(f"お得を読み直せませんでした: {str(e)[:120]}")


def when(it):
    try:
        return datetime.fromisoformat(it["time"]).replace(tzinfo=None)
    except Exception:
        return None


def needs_art(it):
    """写真カードがまだない「承認済み」。カードがある物は、のぼるさんが見た形のまま触らない。"""
    return it["status"] == "承認済み" and not it.get("card")


def media_ready(it):
    return all((it.get(k) or {}).get("url") for k in ("card", "video") if it.get(k))


# ---------- 赤ちゃんのぼるの1枚絵 ----------
# 新しい子を描かない：元の絵（明るい部屋の版 photo2.png）を土台に、表情と場面だけ変える（2026-12-02 に決めた作り方 make3/make6）
BABY_BASE = T.DATA / "work" / "baby" / "photo2.png"
KEEP = ("Photorealistic photograph, not CG, not 3D render, not anime. Keep exactly the same baby as in picture 1: same face "
        "identity, natural skin texture, same real dark brown hair with the small tuft standing on top, same navy blue "
        "long-sleeve clothes, same white bib with light blue stars. Natural one-year-old proportions: big head, short neck, "
        "small narrow shoulders, short chubby arms, small hands with five fingers. Waist-up framing, the baby's face large, "
        "the whole head and hair tuft visible with some space above. Exactly one baby in the picture. No text in the image. ")


def no_baby(text):
    """場面の注文から赤ちゃんの文を抜く（赤ちゃんは picture 1 の子だけにするため）。"""
    keep = [t for t in re.split(r"(?<=[.!?])\s+", text) if not re.search(r"baby|child|kid|toddler|infant|Noboru", t, re.I)]
    return re.sub(r"\(?body only, no face\)?", "only hands and arms visible, no face", " ".join(keep))


def baby_prompt(it):
    b = it["baby"]
    face = FACES.get(str(b.get("face", "happy")).lower(), str(b.get("face", "happy")))
    scene = no_baby(b.get("scene") or it.get("scene") or "")
    use = ("Right next to the baby, an adult's hands use the product from picture 2, which appears as a real object at its "
           "real size with exactly the same shape, color and details, without logo, price or text overlays. "
           if it.get("product") and it.get("images") else "")
    return (KEEP + f"The baby has {face}, watching closely. " + use + f"Setting: {scene} "
            "The baby sits on a soft mat at a safe distance from fire, hot water, knives and chemicals.")


def bubble_card(it, scene_img, out):
    """決まった形（make6）：上にひとこと、下に縦長の絵を大きく、PR と「AIで作ったイメージ｜本物の写真は2枚目」。"""
    Image, ImageDraw, _ = M._pil()
    W, H, B = M.W, M.H, 230
    im = Image.new("RGB", (W, H), (255, 250, 240))
    d = ImageDraw.Draw(im)
    sc = scene_img.resize((W, round(scene_img.height * W / scene_img.width)))
    room = sc.height - (H - B)  # baby.align が "bottom" なら下をそろえる（手に持った物が切れないように）
    top = max(0, room if it["baby"].get("align") == "bottom" else room // 3)
    im.paste(sc.crop((0, top, W, top + H - B)), (0, B))
    line = str(it["baby"].get("line", "")).strip().replace("\n", "")
    for size in (76, 66, 58, 50):  # 文字を切らないよう、2行（小さい時は3行）に収まる大きさにする
        f = M.font(size)
        lines = M.wrap(d, line, f, W - 200)
        if len(lines) > 1:  # 言葉の途中で切らず、「、」「！」などの後で2行に分ける
            cuts = [i + 1 for i, ch in enumerate(line[:-1]) if ch in "、。！？!?…"]
            fits = [[line[:c], line[c:]] for c in cuts
                    if max(d.textlength(line[:c], font=f), d.textlength(line[c:], font=f)) <= W - 200]
            if fits:
                lines = min(fits, key=lambda p: abs(len(p[0]) - len(p[1])))
            elif cuts and size > 50:
                continue  # 区切りで分けられる大きさまで小さくする
        if len(lines) <= (2 if size > 58 else 3):
            break
    step = int(size * 1.24)
    x, y, bh = 30, 18, step * len(lines) + 26
    bw = int(max(d.textlength(ln, font=f) for ln in lines)) + 80
    d.rounded_rectangle((x, y, x + bw, y + bh), radius=50, fill="white", outline=(40, 30, 30), width=6)
    tx = x + bw // 2
    d.polygon([(tx - 26, y + bh - 5), (tx + 30, y + bh - 5), (tx + 14, y + bh + 44)], fill="white")
    d.line([(tx - 26, y + bh - 3), (tx + 14, y + bh + 44), (tx + 30, y + bh - 3)], fill=(40, 30, 30), width=6)
    for k, ln in enumerate(lines):
        d.text((x + 40, y + 12 + step * k), ln, font=f, fill=(40, 30, 30))
    f2 = M.font(32)
    d.rounded_rectangle((W - 112, 24, W - 28, 80), radius=28, fill=(40, 30, 30))
    d.text((W - 70, 52), "PR", font=f2, fill="white", anchor="mm")
    t = "AIで作ったイメージ｜本物の写真は2枚目" if it.get("images") else "AIで作ったイメージ"
    tw = d.textlength(t, font=f2)
    d.rounded_rectangle((W - tw - 70, H - 84, W - 26, H - 24), radius=30, fill=(40, 30, 30))
    d.text((W - tw - 48, H - 54), t, font=f2, fill="white", anchor="lm")
    im.save(out, "JPEG", quality=92)
    return out


def make_baby(it, ai):
    Image, _, _ = M._pil()
    folder = M.MEDIA_DIR / it["id"]
    folder.mkdir(parents=True, exist_ok=True)
    if not BABY_BASE.exists():
        raise M.MediaError("赤ちゃんのぼるの元の絵（photo2.png）がありません")
    if not ai.can_edit():
        raise M.MediaError("絵を直す AI（Qwen-Image-Edit）が入っていません")
    ai.start()
    final = folder / "baby.png"
    if not final.exists():
        product = None
        if it.get("product") and it.get("images"):
            product = folder / "product_ref.png"
            M.fetch_image(it.get("ref_image") or it["images"][0]).save(product)  # 見本として見せるだけ
        ai.edit(BABY_BASE, baby_prompt(it), final, product=product, steps=8)
    out = folder / f"{it['id']}-baby.jpg"
    bubble_card(it, Image.open(final).convert("RGB"), out)
    it["card"] = {"local": str(out.relative_to(T.DATA)), "url": None}
    return [out.name]


# ---------- 1件を作る ----------
def make_one(it, ai):
    it.pop("problems", None)
    if it.get("baby"):
        return make_baby(it, ai)
    made = M.make_for([it], video=bool(it.get("product") and it.get("images")), ai=ai)
    if it.get("problems"):
        raise M.MediaError("; ".join(it["problems"]))
    return made


def upload_and_sync(items):
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    done = M.upload(items, cfg)
    T.save_queue(items)
    sync()
    return done


def sync():
    import threads_cloud
    threads_cloud.sync()


def dispatch(workflow="noborog-threads.yml"):
    r = subprocess.run(["gh", "workflow", "run", workflow, "-R", REPO, "-f", "practice=false"],
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[:200])


KICK_GAP = timedelta(minutes=10)
KICK_MAX = 3


SNS_POSTS = HERE.parent / "ops" / "sns" / "autopost" / "posts.json"


def sns_kick(now=None):
    """YouTube などの予約（ops/sns/autopost/posts.json）も、時間が来たらクラウドの投稿をすぐ動かす。
    2026-12-29：GitHub の15分ごとの予定が8時間ほど空くため。二重には出ない（クラウドの記録が止める）。10分あけて2回まで。"""
    now = now or datetime.now()
    if not SNS_POSTS.exists():
        return []
    due = [p["id"] for p in json.loads(SNS_POSTS.read_text(encoding="utf-8")) if (p.get("approved") or "").strip()
           and not p.get("stop") and now - EXPIRE < datetime.fromisoformat(p["at"]).replace(tzinfo=None) <= now]
    st = load_state()
    ks = st.setdefault("sns_kick", {})
    go = [i for i in due if len(ks.get(i, [])) < 2 and (not ks.get(i) or now - datetime.fromisoformat(ks[i][-1]) >= KICK_GAP)]
    if go:
        dispatch("sns-autopost.yml")
        for i in go:
            ks.setdefault(i, []).append(now.isoformat(timespec="seconds"))
            log(f"すぐ出す見張り：{i} の時間が来たので、SNS の投稿を動かしました（{len(ks[i])}回目）")
        save_state(st)
    return go


def kick():
    """出す時間が来た（3時間以内）「承認済み」「失敗」があれば、クラウドの投稿をすぐ動かす。投稿はクラウドだけがする。"""
    now = datetime.now()
    try:
        sns_kick(now)
    except Exception as e:  # SNS の合図が失敗しても、Threads は止めない
        log(f"SNS の合図が失敗しました: {str(e)[:200]}")
    items = T.load_queue()
    due = [it for it in items if it["status"] in ("承認済み", "失敗") and when(it) and now - EXPIRE < when(it) <= now]
    if not due:
        return 0
    sync()  # クラウドの方で出た物を取りこむ
    items = T.load_queue()
    due = [it for it in items if it["status"] in ("承認済み", "失敗") and when(it) and now - EXPIRE < when(it) <= now
           and not (it["status"] == "失敗" and it.get("tries", 0) >= 3)]
    if not due:
        return 0
    st = load_state()
    ks = st.setdefault("kick", {})
    go = []
    for it in due:
        k = ks.setdefault(it["id"], {"n": 0, "at": ""})
        last = datetime.fromisoformat(k["at"]) if k["at"] else None
        if k["n"] < KICK_MAX and (not last or now - last >= KICK_GAP):
            go.append(it)
    if not go:
        return 0
    dispatch()
    for it in go:
        ks[it["id"]]["n"] += 1
        ks[it["id"]]["at"] = now.isoformat(timespec="seconds")
        log(f"すぐ出す見張り：{it['id']}（{it['time'][5:16]}）の時間が来たので、クラウドの投稿を動かしました（{ks[it['id']]['n']}回目）")
    save_state(st)
    return 0


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--kick", action="store_true")
    a = ap.parse_args(argv)
    if a.kick:
        try:
            return kick()
        except Exception as e:
            log(f"すぐ出す見張りが止まりました: {str(e)[:300]}")
            return 1
    if LOCK.exists() and time.time() - LOCK.stat().st_mtime < 3 * 3600:
        log("前の回がまだ動いているので、今回は休みます")
        return 0
    LOCK.write_text(str(os.getpid()), encoding="utf-8")
    try:
        return run(a.dry)
    except Exception as e:  # 係が止まらないよう、記録して終わる
        log(f"止まりました: {str(e)[:300]}")
        return 1
    finally:
        LOCK.unlink(missing_ok=True)


def run(dry):
    import threads_ai as ai
    start = datetime.now()
    sync()
    items = T.load_queue()
    st = load_state()
    fails = st.setdefault("fails", {})
    kicked = st.setdefault("kicked", {})

    # 1.5 「あと◯人」の人数を、出す直前の本当の数にする
    if not dry:
        try:
            import milestone
            done = milestone.fill(items)
            if done:
                if any((i.get("video") or {}).get("url", 1) is None for i in done):
                    upload_and_sync(items)
                else:
                    T.save_queue(items)
                    sync()
                log(f"人数を今の数にしました：{', '.join(i['id'] for i in done)}")
        except Exception as e:
            log(f"人数の入れかえが止まりました: {str(e)[:200]}")

    # 2. 見張り
    late = [it for it in items if it["status"] in ("承認済み", "失敗") and when(it)
            and start - EXPIRE < when(it) <= start - LATE]
    for it in late:
        log(f"見張り：{it['id']}（{it['time'][5:16]}）がまだ出ていません")
        if dry:
            continue
        if needs_art(it) and fails.get(it["id"], 0) < TRIES:
            try:
                make_one(it, ai)
                T.save_queue(items)
            except Exception as e:
                fails[it["id"]] = fails.get(it["id"], 0) + 1
                log(f"{it['id']} の絵を作れませんでした（絵なしで出ます）: {str(e)[:200]}")
        if not media_ready(it):
            try:
                upload_and_sync(items)
            except Exception as e:
                log(f"公開場所に置けませんでした: {str(e)[:200]}")
        if kicked.get(it["id"], 0) < 2:
            try:
                dispatch()
                kicked[it["id"]] = kicked.get(it["id"], 0) + 1
                log(f"クラウドの投稿をもう一度動かしました（{it['id']}）")
            except Exception as e:
                log(f"クラウドの投稿を動かせませんでした: {e}")
        else:
            log(f"{it['id']} は2回動かしても出ていません。のぼるさんへの報告が必要です")
    save_state(st)

    if not dry:
        refresh_deals(start)

    # 3. 絵を作る（日付の早い順。終わった・期限切れの物は作らない）
    todo = sorted((it for it in items if needs_art(it) and when(it) and when(it) > start - LATE
                   and fails.get(it["id"], 0) < TRIES), key=when)
    log(f"絵がない承認済み：{len(todo)}件" + (f"（{', '.join(i['id'] for i in todo)}）" if todo else ""))
    if dry:
        return 0
    made = 0
    for it in todo:
        if datetime.now() - start > WORK_LIMIT:
            log("今回の時間が終わったので、残りは次の回に作ります")
            break
        try:
            names = make_one(it, ai)
            T.save_queue(items)
            made += 1
            log(f"{it['id']} を作りました: {', '.join(names)}")
        except Exception as e:
            fails[it["id"]] = fails.get(it["id"], 0) + 1
            it.pop("card", None)
            it.pop("video", None)
            T.save_queue(items)
            log(f"{it['id']} は作れなかったので飛ばします（{fails[it['id']]}回目）: {str(e)[:200]}")
        save_state(st)
        # 24時間以内に出る物は、できたらすぐ置く
        if it.get("card") and when(it) - datetime.now() < timedelta(hours=24):
            try:
                upload_and_sync(items)
            except Exception as e:
                log(f"公開場所に置けませんでした: {str(e)[:200]}")
    if any(it["status"] == "承認済み" and it.get("card") and not media_ready(it) for it in items):
        upload_and_sync(items)
        log(f"{made}件の絵を公開場所に置きました")
    return 0


if __name__ == "__main__":
    sys.exit(main())
