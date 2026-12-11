# ママの2つのセリフを VOICEVOX で作り、アクセントと高さを直して、1秒あけてつなぐ
import json, urllib.request, urllib.parse, io, wave, sys
E = "http://127.0.0.1:50021"
def post(path, params, body=None):
    r = urllib.request.Request(E + path + "?" + urllib.parse.urlencode(params), method="POST",
        data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(r).read()
def nz(ms): return [m for m in ms if m["pitch"] > 0]

def line1(sp):
    a = json.loads(post("/audio_query", {"text": "はぁ……ノボちゃん、それ片付けてよ。", "speaker": sp}))
    ph = a["accent_phrases"]
    ph[1]["accent"] = 4            # ノボちゃん は平らに（ノ↓ボちゃん にしない）
    ph = json.loads(post("/mora_pitch", {"speaker": sp}, ph))
    ha = ph[0]["moras"]; p = ha[0]["pitch"]
    ha[0]["pitch"] = p - 0.15; ha[1]["pitch"] = p - 0.45   # ため息：低めから、さらに下がる
    ha[1]["vowel_length"] = 0.45                           # 「ぁ」を長く
    ph[0]["pause_mora"]["vowel_length"] = 0.55             # ため息のあとの間
    last = ph[-1]["moras"]; last[-1]["pitch"] -= 0.12; last[-1]["vowel_length"] *= 1.3   # 「よ」はやさしく下げる
    a["accent_phrases"] = ph
    return a

def line2(sp):
    a = json.loads(post("/audio_query", {"text": "結局、片付けるのは私か。", "speaker": sp}))
    ph = a["accent_phrases"]
    ph = json.loads(post("/mora_pitch", {"speaker": sp}, ph))
    k = nz(ph[0]["moras"]); avg = sum(m["pitch"] for m in k) / len(k)
    for m in k: m["pitch"] = avg - 0.08                    # 「結局」は平らに
    w = ph[-1]; w["is_interrogative"] = False
    ms = w["moras"]; b = ms[0]["pitch"]
    ms[0]["pitch"] = b; ms[1]["pitch"] = b + 0.06
    if ms[2]["pitch"] > 0: ms[2]["pitch"] = b - 0.05
    ms[3]["pitch"] = b - 0.3; ms[3]["vowel_length"] *= 1.4  # 「私か」は下がって終わる
    a["accent_phrases"] = ph
    a["prePhonemeLength"] = 0.5                             # 「……」の間
    return a

def synth(a, sp, speed):
    a["speedScale"] = speed; a["intonationScale"] = 0.9; a["outputSamplingRate"] = 24000
    return post("/synthesis", {"speaker": sp}, a)

sp, out, speed = int(sys.argv[1]), sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 0.95
parts = [synth(line1(sp), sp, speed), synth(line2(sp), sp, speed * 0.95)]
frames = []
for d in parts:
    with wave.open(io.BytesIO(d)) as w: params = w.getparams(); frames.append(w.readframes(w.getnframes()))
sil = b"\x00\x00" * params.framerate * params.nchannels
with wave.open(out, "wb") as w:
    w.setparams(params); w.writeframes(frames[0] + sil + frames[1])
print(out, "できた")
