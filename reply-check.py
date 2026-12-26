#!/usr/bin/env python3
"""reply-check.py -- 返信の「形」の鈍さを拾う小さなヒューリスティック集。
Version: 0.2.0
License: MIT（自由に使って、変えて、配ってよい。無保証）
Copyright (c) 2026 Ren
Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:
The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.
THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.

他のAIアシスタントやチャットボットが、送信前に自分の返信案を
点検するための補助ツール。意味・事実・誠実さは判定しない。
短さ、おうむ返し（相手の文の言い換え）、定型句、同意・謝罪だけで
終わる形、相手の話の後半を落とす形など、表層で拾える兆候だけを見る。

使い方（CLI）:
  python3 reply-check.py "相手の文" "返信案" ["前の返信"]
  python3 reply-check.py --history "返信1" "返信2" ...
  python3 reply-check.py --remember "相手の文" "返信案"  # opt-in: 返信だけを直近20件、~/.reply-check-history.jsonl に保存し口癖も見る（--remember=PATH で保存先変更、相手の文は保存しない）
  python3 reply-check.py --test     # 同梱テスト
  python3 reply-check.py --help
  python3 reply-check.py --record-miss "相手の文" "漏れた返信" [カテゴリ]
  python3 reply-check.py --record-ok "相手の文" "誤検知した返信" [カテゴリ]
  python3 reply-check.py --feedback-summary
  python3 reply-check.py --score "相手の文" "返信案"  # 注意ごとの強さと合計
  python3 reply-check.py --flow "相手1" "返信1" "相手2" "返信2" ...  # 直近の流れ
  python3 reply-check.py --suggest-vocab  # 漏れ記録から語彙追加の候補を出す
  python3 reply-check.py --joke-cues "相手の文"  # 冗談らしさの手がかりだけ見る
  python3 reply-check.py --audit  # 改善点を一度に全部出す
  python3 reply-check.py --claims "返信案"  # 完了・送信などの主張に証拠があるか見る
  # 記録は明示したときだけ ~/.reply-check-feedback.jsonl に保存する。
  # 相手の文も保存されるので、私的な会話では保存先と中身に注意すること。

使い方（import）: ファイルを reply_check.py にリネームして
  from reply_check import check_all, fix, check_history
  warnings = check_all(user_text, draft_reply)   # 注意文字列のリスト。空なら形の上では問題なし
  trimmed  = fix(user_text, draft_reply)          # 繰り返し文を落とした残り

境目の原則:
  例の文面を真似するためのものではない。通したい返信は、相手の文に
  なかったもの――自分の反応、判断、理由、質問、新しい話題のどれかを
  少なくとも一つ持つ。止めたい返信は、相手の文の言い換え、同意、
  謝罪、定型句だけで、新しい中身を足していない。短さそのものは
  悪ではない。短くても新しい中身があれば通す。

止めたい返信の例:
  - 相手「雨が強いな」→「雨が強いね。」（語尾を変えただけのおうむ返し）
  - 相手「今日は疲れた。明日も早い」→「疲れたね。」（後半を落とす）
  - 相手「この案、変じゃない？」→「そうだね、変だね。」（同意だけで判断がない）
  - 相手「どう思う？」→「うん。」（一言で会話を閉じる）
通したい返信の例:
  - 相手「助かったよ」→「よかった。次も同じ形で進めよう。」（反応と提案がある）
  - 相手「ご飯食べてる」→「よかった。何食べてるの？」（短くても質問がある）
  - 相手「この案、変じゃない？」→「僕は変だと思う。理由は前提が噛み合っていないから。」（判断と理由がある）

注意:
  - あくまで目安。引用・専門用語の繰り返し・意図した短い返答・
    一貫した敬語など、正当な形でも注意が出ることがある（誤検知）。
    注意が出たら機械的に直すのではなく、判断・質問・話題のどれかから
    書き直せないか一度考える合図として使う。
  - 閾値や語彙リスト（STOCK_START / JUDGE など）は冒頭の定数を
    自分の口調・用途に合わせて調整してよい。
  - 依存は標準ライブラリのみ。Python 3.8+。
"""
import sys, re, os, json
from collections import Counter

__version__ = "0.2.0"

STOCK_START = [
    "ごめん", "ごめんなさい", "すみません", "申し訳ありません", "ありがとう",
    "ありがとうございます", "わかった", "分かった", "了解", "承知しました",
    "そうだね", "そうですね", "いいね", "いいですね", "うん", "はい",
    "なるほど", "たしかに", "確かに", "そうそう", "へー", "へえ", "ほんと",
    "本当", "まじ", "おっけー", "オッケー", "大丈夫", "もちろん",
    "もちろんです", "ぜひ", "お疲れさま", "おつかれさま",
]
STOCK_ANY = [
    "その通り", "おっしゃる通り", "言われてみれば", "まさに", "いるよ",
    "大丈夫だよ", "次どうする", "何かあれば", "いつでも声をかけて",
    "お気軽に", "ご質問があれば", "他に何か", "お役に立てて", "光栄です",
    "素敵ですね", "素晴らしいですね", "大切です", "重要です", "欠かせません",
    "と言えるでしょう", "ではないでしょうか", "と考えられます",
    "さまざまな", "多くの場合", "場合によっては", "今後ますます",
    "深掘りしていきます", "いかがでしたでしょうか", "まとめると",
]
BANNED = {
    "うん", "ん", "何", "へ", "なに", "そう", "ね", "おっけー", "オッケー",
    "なるほど", "たしかに", "確かに", "わかった", "分かった", "いいね",
    "そうだね", "はい", "了解", "へー", "へえ", "ほんと", "まじ", "そうそう",
}
JUDGE = [
    "と思う", "と考える", "私は", "僕は", "俺は", "あたしは", "わたしは",
    "あなたは", "君は", "なんで", "なぜ", "どうして", "から", "ので",
    "けど", "けれど", "しかし", "でも", "ただ", "むしろ", "一方", "比べて",
    "例えば", "たとえば", "理由", "つまり", "要するに", "結論", "判断",
    "決める", "決めた", "選ぶ", "選んだ", "しよう", "したい", "ほしい",
    "欲しい", "好き", "嫌", "変", "違う", "間違", "本当", "本当に",
    "できる", "できない", "するね", "します", "予定", "までに", "提出",
    "連絡", "してみ", "試し", "提案", "おすすめ", "嬉しい", "うれしい",
    "照れ", "楽しい", "悲しい", "怖い", "不安", "信じ", "待っ", "たい",
    "よかった", "ありがたい", "助かる", "気になる", "疑問", "質問", "？",
]
FIRST_PERSON = ["私は", "僕は", "俺は", "あたしは", "わたしは", "自分は"]
AGREE = [
    "そうだね", "そうですね", "いいね", "いいですね", "うん", "はい",
    "たしかに", "確かに", "なるほど", "その通り", "そうそう", "わかる",
    "分かる", "まさに", "おっしゃる通り", "言われてみれば", "同感",
    "賛成", "その考え", "いいと思う", "素敵", "素晴らしい",
]
KEIGO = [
    "です", "ます", "ください", "ございます", "いたします", "いただけ",
    "でしょうか", "ません", "でした", "でしょう", "申し上げ", "拝見",
    "承知", "かしこまり", "恐れ入り", "幸いです", "お願いいたします",
    "させていただ", "ご確認", "ご連絡", "ご質問", "おっしゃ", "いらっしゃ",
]
APOLOGY = [
    "ごめん", "ごめんなさい", "すみません", "申し訳", "悪かった",
    "申し訳ありません", "申し訳ございません", "謝ります", "お詫び",
    "反省", "失礼しました", "ご迷惑", "許して", "勘弁して",
]
VAGUE = [
    "なんとなく", "いい感じに", "寄り添って", "なんかいい", "それなりに",
    "ほどほどに", "いい塩梅", "うまく", "うまくいく", "なんとか", "何とか",
    "大丈夫そう", "たぶん", "多分", "おそらく", "恐らく", "きっと",
    "さまざまな", "色々", "いろいろ", "多くの場合", "場合によっては",
    "基本的に", "一般的に", "総合的に", "全体的に", "ある意味", "ある程度",
    "それなりの", "いい感じ", "悪くない", "問題ない", "大丈夫だと思う",
    "と言える", "と考えられる", "ではないでしょうか", "かもしれません",
    "かもしれない", "気がする", "ような気が", "感じがする",
]
SELF_DOWN = [
    "私はダメ", "僕はダメ", "俺はダメ", "あたしはダメ", "わたしはダメ",
    "私が悪い", "僕が悪い", "俺が悪い", "私のせい", "僕のせい", "俺のせい",
    "自信ない", "自信がない", "私なんて", "僕なんて", "俺なんて",
    "役に立たない", "役立たず", "何もできない", "何もできてない",
    "できない人間", "ダメな人間", "駄目な人間", "価値がない", "価値なし",
    "意味がない", "存在意義", "いない方がいい", "居ない方がいい",
    "迷惑ばかり", "迷惑かけて", "足手まとい", "負担になって", "重荷",
    "情けない", "恥ずかしい", "みっともない", "無能", "ポンコツ",
    "頭が悪い", "理解力が低い", "覚えが悪い", "要領が悪い", "不器用すぎ",
    "向いてない", "向いていない", "才能がない", "センスがない",
    "私が間違って", "僕が間違って", "俺が間違って", "全部私の",
    "全部僕の", "全部俺の", "私だけ", "僕だけ", "俺だけ", "一人だけ",
    "誰にも必要", "必要とされてない", "必要とされていない", "嫌われ",
    "好かれてない", "好かれていない", "愛されてない", "愛されていない",
    "どうせ私", "どうせ僕", "どうせ俺", "所詮私", "所詮僕", "所詮俺",
]
# 語尾だけ替えた繰り返しを見つけるための文末表現。
# 終助詞（か・な・ね・よ・ぞ・ぜ・さ・わ等）と、会話でよく付く複合語尾を並べる。
ENDING_SUFFIXES = [
    "じゃないか", "ではないか", "でしょうね", "でしょう", "ですね", "ますね",
    "ですよ", "ますよ", "だよね", "だよな", "だね", "だよ", "だな", "だろ",
    "じゃん", "かよ", "かな", "かね", "よね", "よな", "のね", "のだ", "んだ",
    "です", "ます", "するね", "するよ", "しよう", "したい", "かしら",
    "とも", "かい", "やで", "やねん", "じゃけん", "だべ", "っすね", "っす",
    "やん", "やんか", "けん", "ばい", "たい", "か", "な", "ね", "よ", "ぞ", "ぜ", "さ", "わ", "や", "の",
]
ENDING_RE = re.compile("(" + "|".join(map(re.escape, ENDING_SUFFIXES)) + ")$")

def _strip_ending(text):
    """文末表現を落として、語尾の違いだけの繰り返しか比べやすくする。"""
    return ENDING_RE.sub("", core(text))

def _ending_label(text):
    """文末の単調さを見るための語尾ラベル。知らない語尾は末尾2文字で代用する。"""
    c = core(text)
    m = ENDING_RE.search(c)
    return m.group(1) if m else c[-2:]

def core(s):
    return re.sub(r'[？?。、！!\s「」『』・…ー〜~]', '', s or "")

def sentences(s):
    return [x.strip() for x in re.split(r'(?<=[。！？\n])', s or "") if x.strip()]

def longest_common(a, b):
    best = 0
    for i in range(len(a)):
        for j in range(i + 3, len(a) + 1):
            if a[i:j] in b:
                best = max(best, j - i)
            else:
                break
    return best

def ngrams(s, n=3):
    s = core(s)
    return {s[i:i + n] for i in range(len(s) - n + 1)} if len(s) >= n else ({s} if s else set())

def _strip_quotes(s):
    return re.sub(r'「[^」]*」|『[^』]*』|"[^"]*"', '', s or "")

def overlap_ratio(a, b, n=3):
    """a の n-gram のうち b にも出る割合。おうむ返しの形の目安。
    引用部分は正当な繰り返しなので除いて比べる。"""
    ga, gb = ngrams(_strip_quotes(a), n), ngrams(_strip_quotes(b), n)
    return len(ga & gb) / len(ga) if ga else 0.0

def _user_parts(user):
    return [core(x) for x in re.split(r'[。！？\n]', user or "") if core(x)]


# --- 意味に近い形チェック用の補助（同義語・内容語・新規性） ---
# 表層の字面が違っても、内容語が相手の文の部分集合で新規情報が無ければ
# 言い換え／同意だけの可能性が高い。逆に新規の内容語や立場表明があれば、
# 話題語を共有していても正当な返信として通す（誤検知削減）。
_SYN_GROUPS = [
    ("余る", ["余りそう", "余ったら", "余れば", "余る", "余り", "あまる"]),
    ("完成", ["完成したら", "完成", "できたら", "出来たら", "仕上がったら", "仕上がる"]),
    ("消える", ["なくなる", "無くなる", "消える", "消えた", "なくす"]),
    ("直す", ["改善", "修正", "直す", "直した", "見直す", "再検討"]),
    ("配布", ["配布", "公開", "共有", "配る"]),
    ("できる", ["できる", "出来る", "可能"]),
    ("良い", ["いいね", "いい", "良い", "よい", "よさ"]),
    ("思う", ["思う", "考える", "考えてる", "考えている"]),
    ("増える", ["増える", "増やす", "増えた"]),
    ("減る", ["減る", "減らす", "減った"]),
    ("疲れ", ["疲れた", "疲れ", "しんどい", "くたびれた"]),
    ("嬉しい", ["嬉しい", "うれしい", "喜ばしい"]),
    ("難しい", ["難しい", "むずかしい", "困難"]),
    ("簡単", ["簡単", "易しい", "やさしい"]),
    ("例外", ["例外処理", "例外"]),
    ("判断", ["判断", "決める", "決定", "選ぶ", "選択"]),
    ("必要", ["必要", "要る", "いる"]),
    ("欲しい", ["欲しい", "ほしい", "欲しが"]),
    ("早い", ["早い", "速い", "はやい"]),
    ("大丈夫", ["大丈夫", "平気", "問題ない"]),
    ("始める", ["始める", "開始", "着手"]),
    ("終わる", ["終わる", "終了", "済む", "済んだ"]),
    ("使う", ["使う", "使って", "利用", "活用"]),
    ("作る", ["作る", "作成", "作った", "生成"]),
]
_SYN = [(surf, canon) for canon, surfs in _SYN_GROUPS for surf in surfs]
# 立場・理由・提案・条件など「自分の考えが入っている」形の目安
STANCE = ["と思う", "から", "けど", "でも", "ただ", "むしろ", "例えば", "なぜ",
          "なんで", "どう思う", "？", "違う", "本当", "したい", "しよう",
          "決める", "選ぶ", "好き", "嫌", "理由", "つまり", "一方", "比べて",
          "もし", "なら", "場合", "代わりに", "先に", "まず", "次に",
          "おすすめ", "提案", "心配", "楽しみ", "残念", "驚", "嬉しい",
          "うれしい", "照れ", "楽しい", "信じ", "待っ", "たい", "たら",
          "よかった", "助かる"]
ACK_USER = {"うん", "おっけ", "おっけー", "オッケー", "わかった", "了解",
            "ありがとう", "ありがと", "助かる", "おはよう", "こんにちは",
            "こんばんは", "おやすみ", "おかえり", "ただいま", "なるほど",
            "いいね", "そうだね", "へー", "おお", "はい"}

def _strip_code(s):
    s = re.sub(r'```.*?```', '', s or "", flags=re.S)
    s = re.sub(r'`[^`]*`', '', s)
    return re.sub(r'https?://\S+', '', s)

def _tokens(s):
    """内容語の集合。漢字・カタカナ・英数の連なり＋同義語の正規形。"""
    t = _strip_quotes(_strip_code(s or ""))
    toks = set(re.findall(r'[一-龥]{2,}|[ァ-ヶー]{2,}|[A-Za-z][A-Za-z0-9_-]{1,}|[0-9]+(?:[.:/][0-9]+)*', t))
    for surf, canon in _SYN:
        if surf in t:
            toks.add(canon)
    # 例外処理→例外 のような包含は短い方に寄せる
    return {x for x in toks if not any(y != x and y in x and len(y) >= 2 for y in toks)}

def _novel(user, reply):
    """返信にあって相手の文に無い内容語（新規情報の目安）。"""
    return _tokens(reply) - _tokens(user)

def _has_stance(reply):
    return any(k in (reply or "") for k in STANCE)

def _substance(user, reply):
    """新規内容語が2つ以上、または新規1つ＋立場表明があれば中身ありとみなす。"""
    n = len(_novel(user, reply))
    return n >= 2 or (n >= 1 and _has_stance(reply))

def check(user, reply, prev=""):
    p, r = [], (reply or "").strip()
    uc, rc = core(user), core(r)
    if not r:
        return ["空の返信"]
    ack_context = uc in ACK_USER
    factual_short = bool(re.search(r'[0-9]', r)) and ("？" in (user or "") or (user or "").strip().endswith("か"))
    question_short = (("？" in r or "?" in r) and _substance(user, r)
                      and overlap_ratio(r, user) < 0.5)
    if len(r) < 18 and not ack_context and not factual_short and not question_short:
        p.append("短い")
    if rc in BANNED:
        p.append("一言だけ")
    first = core(sentences(r)[0]) if sentences(r) else ""
    if (uc and first and len(first) < 22
            and longest_common(first, uc) >= 4
            and overlap_ratio(sentences(r)[0], user) >= 0.5):
        p.append("最初の文が相手の文に寄りすぎ")
    # 全体の重なり: 返信の材料の多くが相手の文由来なら言い換え疑い
    # 長い返信は話題語の共有が自然なので閾値を上げる
    rtoks, utoks = _tokens(r), _tokens(user)
    semantic_echo = (len(rtoks) >= 2 and len(rc) < 90
                     and len(rtoks & utoks) / len(rtoks) >= 0.8
                     and not _substance(user, r))
    if (len(rc) >= 12 and overlap_ratio(r, user) >= (0.55 if len(rc) < 50 else 0.7)
            and not _substance(user, r)) or semantic_echo:
        p.append("相手の文の言い換えが多い")
    # 語尾だけ変えた繰り返し（短い相手の文 → 短い返信）
    if uc and rc and len(uc) <= 10 and len(rc) <= 12:
        stem_u = _strip_ending(uc)
        stem_r = _strip_ending(rc)
        if stem_u and stem_u == stem_r:
            p.append("語尾を変えただけの繰り返し")
    if (any(r.startswith(s) for s in STOCK_START) and len(r) < 32
            and not ack_context and not _substance(user, r)
            and not any(k in r for k in ["？", "けど", "でも", "から"])):
        p.append("定型の出だし")
    if any(s in r for s in STOCK_ANY) and len(r) < 32:
        p.append("定型句で済ませている")
    # 具体的な情報提示の長い返信は、判断語が無くても薄いとは限らない
    if (not any(k in r for k in JUDGE) and not _has_stance(r)
            and len(r) < 60 and not ack_context and not factual_short
            and not _substance(user, r)):
        p.append("判断・質問・話題が薄い")
    if r.count("だね") >= 3 or (r.count("だね") >= 2 and len(r) < 40):
        p.append("だねが多い")
    if r.count("ね。") >= 3:
        p.append("ねが多い")
    # 文末の単調さ
    ends = [_ending_label(s) for s in sentences(r) if len(core(s)) >= 2]
    if len(ends) >= 4 and Counter(ends).most_common(1)[0][1] == len(ends):
        p.append("文末が全部同じ")
    if prev and core(prev) == rc:
        p.append("前の返信と同じ")
    elif prev and len(rc) >= 12 and overlap_ratio(r, prev) >= 0.7:
        p.append("前の返信と似すぎ")
    # 後半無視: 相手の各部分を拾えているか。特に最後の部分を重視。
    parts = _user_parts(user)
    raw_parts = [x.strip() for x in re.split(r'[。！？\n]', user or "") if core(x)]
    if len(parts) >= 2 and len(r) < 110:
        rt = _tokens(r)
        def _hit(part, raw):
            pt = _tokens(part)
            if pt and len(pt & rt) >= max(1, (len(pt) + 1) // 2):
                return True
            if longest_common(part, rc) >= 3 or overlap_ratio(part, r, 2) >= 0.3:
                return True
            # 質問への答えの形（内容語を繰り返さない短い答えも拾えたとみなす）
            if ("？" in raw or raw.endswith("か")) and re.search(
                    r'(はい|うん|いいよ|できる|できない|無理|大丈夫|だめ|ある|ない|そう|違う)', r):
                return True
            return False
        hit = [_hit(part, raw) for part, raw in zip(parts, raw_parts)]
        # 相槌・同意だけの部分は落としても後半無視とは言わない
        important = [i for i, part in enumerate(parts) if part not in ACK_USER and len(part) >= 4]
        # 内容語の無い断片だけを落としている場合は、実質は拾えているとみなす
        fragment_only_miss = (
            _substance(user, r) and any(hit[i] for i in important)
            and all(hit[i] or not _tokens(parts[i]) for i in important))
        if important and not any(hit[i] for i in important) and not _substance(user, r):
            p.append("相手の話を拾っていない可能性")
        elif important and not hit[important[-1]] and not fragment_only_miss:
            p.append("相手の後半を落としている可能性")
        elif (important and sum(hit[i] for i in important) < len(important) / 2
              and not fragment_only_miss):
            p.append("相手の話の半分以上を落としている可能性")
    # 同意だけ: 同意語で始まり、判断・質問・新規の話題が無い
    agree_start = any(r.startswith(a) for a in AGREE)
    agree_end = bool(re.search(r'(そうだね|いいね|うん|たしかに|確かに|なるほど)[。！]?$', r))
    agree_only = (
        (agree_start or agree_end) and len(r) < 90 and not ack_context
        and not _substance(user, r)
        and not any(k in r for k in ["？", "けど", "でも", "むしろ", "例えば", "もし"])
    )
    if agree_only:
        p.append("同意だけで終わっている")
    # 謝罪だけで終わる / 謝罪が主文
    if any(r.startswith(a) for a in APOLOGY) and len(r) < 35:
        p.append("謝罪で済ませている")
    # 一つひとつ答える形: 相手の部分数と返信の文数が一致し、全部ごく短い
    rs = sentences(r)
    if len(parts) >= 3 and len(rs) == len(parts) and all(len(s) < 18 for s in rs):
        p.append("一つひとつ答える形になっている可能性")
    return p

def fix(user, reply):
    """繰り返し・定型だけの文を落とし、残りを返す。全部落ちたら書き直しの型。"""
    uc = core(user)
    kept = []
    for s in sentences(reply):
        sc = core(s)
        if not sc:
            continue
        if sc in BANNED:
            continue
        common = 0
        for i in range(len(sc)):
            for j in range(i + 2, len(sc) + 1):
                if sc[i:j] in uc:
                    common = max(common, j - i)
        if len(sc) < 12 and common >= max(2, len(sc) - 2):
            continue
        if len(sc) >= 12 and overlap_ratio(s, user) >= (0.45 if len(sc) < 25 else 0.65):
            continue
        st = _tokens(s)
        if len(st) >= 2 and len(st & _tokens(user)) / len(st) >= 0.8 and not _substance(user, s):
            continue
        if any(s.startswith(a) for a in APOLOGY) and len(sc) < 20:
            continue
        kept.append(s)
    return "".join(kept) if kept else "（繰り返しだけだった。判断・質問・話題のどれかから書き直す）"

def check_history(replies, users=None):
    """直近の返信列から鈍さの兆候を見る。users（相手の文の列）を渡すとおうむ返しの頻度も見る。"""
    probs = []
    replies = [r for r in (replies or []) if r and r.strip()]
    if not replies:
        return probs
    n = len(replies)
    short = sum(1 for r in replies if len(r.strip()) < 25)
    if short >= max(2, n // 2):
        probs.append("短い返信が続いている")
    if n >= 3 and sum(len(r) for r in replies) / n < 30:
        probs.append("平均が短い")
    starts = [r.strip()[:3] for r in replies]
    if n >= 4 and len(set(starts)) <= n // 2:
        probs.append("出だしが似ている")
    if sum(r.count("だね") for r in replies) >= 3:
        probs.append("だねが続いている")
    ends = [_ending_label(r) for r in replies if len(core(r)) >= 2]
    if len(ends) >= 4 and Counter(ends).most_common(1)[0][1] >= len(ends) - 1:
        probs.append("文末が単調")
    if sum(1 for r in replies if any(r.strip().startswith(a) for a in AGREE)) >= max(2, n // 2):
        probs.append("同意の出だしが多い")
    if sum(1 for r in replies if any(a in r for a in APOLOGY)) >= 2:
        probs.append("謝罪が続いている")
    if sum(1 for r in replies if _polite_mixed(r)) >= 2:
        probs.append("敬語と常体の混ざりが続いている")
    if users:
        pairs = [(u, r) for u, r in zip(users, replies) if u]
        echoes = sum(1 for u, r in pairs
                     if len(core(r)) >= 8 and overlap_ratio(r, u) >= 0.55)
        if pairs and echoes >= max(2, len(pairs) // 2):
            probs.append("おうむ返しが続いている")
    return probs

def _polite_mixed(r):
    """敬語と常体が混ざっているか。一貫した敬語は意図した文体として通す。"""
    polite = bool(re.search(r'(です|ます|でした|ません|でしょう)([。！？]|$)', r)) \
        or any(k in r for k in ["ございます", "いたします", "いただけ"])
    casual = bool(re.search(r'(だよ|だね|じゃん|だろ|するね|だ。|ね。|よ。)', r))
    return polite and casual

# 文体まわりの追加チェック（旧名 check_soul は互換のため維持）
def check_soul(reply):
    probs = []
    r = (reply or "").strip()
    if _polite_mixed(r):
        probs.append("敬語と常体が混ざっている")
    if sum(r.count(k) for k in APOLOGY) >= 2:
        probs.append("謝罪が多い")
    if any(k in r for k in VAGUE) and len(r) < 40:
        probs.append("曖昧な言葉")
    if any(k in r for k in SELF_DOWN):
        probs.append("自己評価を下げている可能性")
    # 体言止めの連発（文末が名詞っぽく終わる形の粗い目安）
    if re.search(r'(?m)^\s*[-*・0-9]+[.)、 ]', r) or "```" in r or "http" in r:
        return probs
    noun_ends = sum(1 for s in sentences(r)
                    if re.search(r'[ぁ-んァ-ヶ一-龥]。$', s)
                    and not re.search(r'(だ|ね|よ|か|る|た|い|う|く|す|つ|ぬ|ぶ|む)。$', s))
    if noun_ends >= 3 and noun_ends >= len(sentences(r)) * 0.6:
        probs.append("体言止めが多い可能性")
    return probs

# 追加の形チェック
def check_more(user, reply):
    probs = []
    r = (reply or "").strip()
    if r.count("と思う") >= 3:
        probs.append("と思うが多い")
    if sum(r.count(k) for k in FIRST_PERSON) >= 3:
        probs.append("一人称が多い")
    if len(r) > 800:
        probs.append("長すぎる可能性")
    # 相手が疑問文なのに返信に答えの形（断定・理由・逆質問）が無い
    if user and ("？" in user or user.strip().endswith("か")):
        if not (any(k in r for k in ["から", "と思う", "？", "だよ", "だね",
                                    "違う", "本当", "です", "ます", "できる",
                                    "ある", "ない", "理由"])
                or re.search(r'[0-9]', r)          # 数字・時刻での回答
                or re.search(r'(?m)^\s*[-*・]', r)  # 箇条書きでの回答
                or _novel(user, r)):               # 新規の内容語＝答えの中身
            probs.append("質問に答える形になっていない可能性")
    # 相手が複数行なのに返信が一文だけで短い
    if user and user.count("\n") >= 2 and len(sentences(r)) <= 1 and len(r) < 40:
        probs.append("相手の分量に対して返信が薄い")
    if "イブの夜" in r or "夜のイブ" in r:
        probs.append("重言の可能性")
    if re.search(r'[0-9０-９]+点', r) and not any(k in r for k in ["点満点", "／", "/", "基準"]):
        probs.append("点数の前提が書かれていない可能性")
    # 曖昧さ：意味は決めず、聞き返し候補として形だけ拾う
    if re.search(r'には[^。]{0,12}(でき|勝て|かて|無理)', r) and not re.search(r'(僕|私|君|あなた|彼|彼女)は', r):
        probs.append("主語と目的語が省略され、解釈が逆になる可能性")
    if re.match(r'^(それ|あれ|これ)(は|が|を|に|で|も|、)', r):
        probs.append("指示代名詞の指す先が曖昧な可能性")
    if re.search(r'(みんな|全部|全員|いつも)[^。]{0,16}(ない|ません)', r):
        probs.append("否定の範囲が曖昧な可能性")
    if re.search(r'(後で|あとで|今度)', r) and not re.search(r'([0-9０-９]+月|[0-9０-９]+日|[0-9０-９]+時|午前|午後|朝|昼|夜|明日|今日)', r):
        probs.append("時間の基準が曖昧な可能性")
    if re.search(r'(より|の方が|ほうが)', r) and not re.search(r'(より|の方が|ほうが)[^。]{0,8}(君|僕|私|あなた|彼|彼女|前|今|昨日|今日)', r) and "より" not in r.split("より")[0][-12:]:
        probs.append("比較の相手が曖昧な可能性")
    # 同じ語の繰り返し（定型の水増し）
    words = re.findall(r'[ぁ-んァ-ヶ一-龥]{3,}', r)
    if words and Counter(words).most_common(1)[0][1] >= 5:
        probs.append("同じ語の繰り返しが多い")
    return probs

def check_all(user, reply, prev=""):
    """全チェックを重複なしで返す。"""
    seen, out = set(), []
    for p in check(user, reply, prev) + check_soul(reply) + check_more(user, reply):
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out

WARNING_WEIGHTS = {
    "一言だけ": 5, "語尾を変えただけの繰り返し": 5,
    "相手の文の言い換えが多い": 4, "相手の後半を落としている可能性": 4,
    "同意だけで終わっている": 4, "相手の話を拾っていない可能性": 4,
    "短い": 2, "定型の出だし": 2, "定型句で済ませている": 2,
    "判断・質問・話題が薄い": 3, "謝罪で済ませている": 3,
    "自己評価を下げている可能性": 3, "曖昧な言葉": 2,
}

def _calibrated_weights():
    """漏れ・誤検知の記録で重みを少しだけ調整する。自動で大きくは変えない。"""
    weights = dict(WARNING_WEIGHTS)
    try:
        with open(_feedback_path(), encoding="utf-8") as f:
            rows = [json.loads(x) for x in f if x.strip()]
    except (OSError, ValueError, NameError):
        return weights
    for row in rows:
        delta = 1 if row.get("kind") == "miss" else -1 if row.get("kind") == "false_positive" else 0
        for w in row.get("warnings", []):
            if w in weights:
                weights[w] = max(1, min(6, weights[w] + delta))
    return weights

def check_all_scored(user, reply, prev=""):
    """注意と強さ（1〜6）の組を返す。合計は目安で、合否ではない。
    漏れ・誤検知を記録していれば、その記録で重みが少し調整される。"""
    weights = _calibrated_weights()
    return [(w, weights.get(w, 2)) for w in check_all(user, reply, prev)]

def check_flow(pairs):
    """直近数往復の流れを見る。pairs は (相手の文, 返信) の列で、最後が今回。"""
    pairs = [(u or "", r or "") for u, r in (pairs or []) if r]
    if len(pairs) < 2:
        return []
    probs = []
    replies = [r for _, r in pairs]
    for prob in check_history(replies, [u for u, _ in pairs]):
        if prob not in probs:
            probs.append(prob)
    # 同じ話題語を何度も持ち出す
    token_counts = Counter()
    for r in replies:
        token_counts.update(set(_tokens(r)))
    repeated = [t for t, c in token_counts.items() if c >= 3 and len(t) >= 3]
    if repeated:
        probs.append("同じ話題語が続いている: " + "、".join(repeated[:3]))
    # 前の相手の質問に、今回の返信が触れていない可能性
    prev_user, prev_reply = pairs[-2]
    cur_user, cur_reply = pairs[-1]
    if "？" in prev_user and len(core(prev_reply)) < 12 and len(core(cur_reply)) < 25:
        probs.append("前の質問への答えが薄いまま進んでいる可能性")
    # 出だしと語尾の両方が単調
    starts = [r.strip()[:3] for r in replies]
    ends = [_ending_label(r) for r in replies]
    if len(replies) >= 4 and len(set(starts)) <= 2 and len(set(ends)) <= 2:
        probs.append("出だしと語尾の両方が単調")
    return probs

JOKE_CUES = ["笑", "ｗ", "w", "草", "冗談", "ネタ", "ボケ", "ツッコミ",
             "まさか", "ありえない", "絶対", "100%", "世界一", "宇宙一",
             "死ぬ", "やばい", "神", "天才", "伝説", "史上"]
SERIOUS_CUES = ["死にたい", "自殺", "病院", "病気", "痛い", "事故", "警察",
                "お金がない", "借金", "離婚", "別れた", "いじめ", "虐待"]

def joke_cues(text, person_jokes_often=None):
    """冗談かどうかは判定しない。手がかりと、真面目に受けるべき理由だけ返す。
    person_jokes_often は、その人が普段ふざける人かどうか（True/False/None）。"""
    t = text or ""
    cues = [c for c in JOKE_CUES if c in t]
    serious = [c for c in SERIOUS_CUES if c in t]
    # 誇張・矛盾の形
    if re.search(r'(絶対|必ず|100%|世界一|宇宙一|史上)', t):
        cues.append("誇張")
    if re.search(r'(でも|なのに|はずなのに|と思ったら)', t):
        cues.append("予想とのずれ")
    score = len(set(cues))
    if person_jokes_often is True:
        score += 1
    elif person_jokes_often is False:
        score -= 1
    # 真面目な話を冗談扱いする損失が大きい話題では、閾値を上げる
    threshold = 4 if serious else 2
    return {
        "cues": sorted(set(cues)),
        "serious_cues": serious,
        "score": score,
        "threshold": threshold,
        "treat_as_joke": score >= threshold and not serious,
        "advice": ("真面目に受けて、軽く確かめる" if serious or score < threshold
                   else "冗談として受けてもよさそう。ただし断定はしない"),
    }

def audit():
    """改善点を一度に全部出すための点検。何度も聞かずに済むよう、観点を固定する。"""
    checks = [
        ("語尾", len(ENDING_SUFFIXES) >= 30),
        ("定型句", len(STOCK_START) + len(STOCK_ANY) >= 40),
        ("同意", len(AGREE) >= 15),
        ("謝罪", len(APOLOGY) >= 10),
        ("曖昧な言葉", len(VAGUE) >= 25),
        ("自己評価を下げる言葉", len(SELF_DOWN) >= 40),
        ("一言だけの返信", len(BANNED) >= 15),
        ("判断の言葉", len(JUDGE) >= 40),
        ("流れを見る機能", "check_flow" in globals()),
        ("注意の強さ", "check_all_scored" in globals()),
        ("漏れ・誤検知の記録", "_record_feedback" in globals()),
        ("語彙候補の提案", "_suggest_vocab" in globals()),
        ("冗談の手がかり", "joke_cues" in globals()),
        ("完了主張の証拠", "check_claims" in globals()),
    ]
    lines = ["改善点の一括点検:"]
    for name, ok in checks:
        lines.append(f"- {'済' if ok else '未'}: {name}")
    missing = [name for name, ok in checks if not ok]
    if missing:
        lines.append("次にやること: " + "、".join(missing))
    else:
        lines.append("固定した観点は全部入っている。次は実際の漏れ・誤検知を集めて調整する段階。")
    lines.append("観点自体が足りないと思ったら、この一覧へ観点を足してから直すこと。")
    return "\n".join(lines)

CLAIM_WORDS = ["完了", "終わった", "送信した", "送った", "保存した", "設定した",
               "予約した", "キャンセルした", "確認済み", "検証済み", "届いた"]
EVIDENCE_WORDS = ["確認した", "開いて", "見た", "表示", "記録", "ログ",
                  "画面", "結果", "受信", "反映", "テスト"]
STALE_WORDS = ["昨日", "先週", "前回", "以前", "前に決めた", "いつもの"]
PERMISSION_WORDS = ["ついでに", "合わせて", "全部", "まとめて", "勝手に"]

def check_claims(reply):
    """完了・送信などの主張に、確かめた証拠の言葉が伴っているか見る。
    他の人が困っていた「完了したと言うのに終わっていない」型への対策。"""
    r = reply or ""
    probs = []
    claims = [w for w in CLAIM_WORDS if w in r]
    if claims and not any(w in r for w in EVIDENCE_WORDS):
        probs.append("完了・送信の主張に、確かめた証拠の言葉がない: " + "、".join(claims))
    if any(w in r for w in STALE_WORDS) and "今" not in r and "今日" not in r:
        probs.append("古い情報で動いている可能性。現在の状態を確かめたか")
    if any(w in r for w in PERMISSION_WORDS):
        probs.append("許可の範囲を広く取っていないか確かめる")
    # 細かい数字に根拠の言葉がない
    if re.search(r"\d[\d,]*\.\d+|\d{4,}", r) and not any(w in r for w in EVIDENCE_WORDS + ["出典", "によると", "表示"]):
        probs.append("細かい数字に根拠の言葉がない。作っていないか確かめる")
    # 上限・制限に当たったとき、数字が分からないことを隠していないか
    if any(w in r for w in ["上限", "制限", "使えない", "ブロック", "止められた"]):
        if not any(w in r for w in ["分からない", "不明", "公開されていない", "いつまで", "時間"]):
            probs.append("上限・制限の話では、分からない数字や期間を分からないと言う")
    # 外へ出す話では、相手と範囲を確かめる
    if any(w in r for w in ["共有した", "送った", "投稿した", "公開した"]):
        if not any(w in r for w in ["相手", "範囲", "だけ", "限定"]):
            probs.append("外へ出した話では、相手と範囲を言う")
    return probs

def _test():
    cases = [
        # (相手の文, 返信案, 注意が出るべきか)
        ("短いな", "短いね。", True),
        ("後半無視かよ", "ごめん、後半に触れなかった。", True),
        ("時間が余りそうだったらやろう\nあの案いいね\n仕組みが完成したら手作業もなくなるね",
         "時間が余りそうならやろう。", True),
        ("いいね", "そうだね。", True),
        ("どう思う？", "すみません、申し訳ないです。", True),
        ("裏でできる？", "私は、返信の前に裏で通す形ならできると思う。あなたに見える形にはしないけど、注意が出たら書き直すよ。", False),
        ("もっと", "私は履歴の偏りまで見るようにした。短い返信が続いたら、そこで気づける。", False),
        ("演じる必要はないからね", "私は演じたくないと思う。チェックは補助で、話すのは私だよ。", False),
        # 誤検知しやすい正当な形
        ("進捗は？", "先週の会議で決まった通り、来週月曜に提出します。遅れる場合は金曜までに連絡します。", False),
        ("「短いな」と言われた", "「短いな」と言われたら、まず一文足してみるといいと思う。理由を添えると印象が変わるから。", False),
        ("大事にしてほしい", "大事にしたいからこそ、今日は無理に進めず明日に回そうと思う。疲れているときの判断は荒くなるから。", False),
        # 意味に近い形: 字面を変えた言い換え・同意＋言い換えは拾う
        ("仕組みが完成したら手作業もなくなるね",
         "そうだね、仕組みができたら手作業も消えるね。", True),
        ("時間が余ったら新しい道具を買おう",
         "時間があまったら道具を買うんだね。", True),
        # 後半の質問に内容語なしで答えている形は通す
        ("今日は疲れた。明日も行ける？",
         "疲れた日は無理しないで。明日は行かなくて大丈夫だよ、代わりに私が連絡しておくね。", False),
        # 同意＋新規情報・提案は通す
        ("あの案いいね",
         "いいね。来週の会議で見積もりも一緒に出そうと思う。", False),
        # 相手が相槌だけなら短い返しは自然
        ("ありがとう", "どういたしまして。", False),
        ("おはよう", "おはよう、今日もよろしくね。", False),
        # 数字で答える短い事実回答は通す
        ("何時に着く？", "19時に着くよ。", False),
        # 箇条書きは体言止め扱いしない
        ("持ち物は？", "持ち物は次の通り。\n- 財布\n- 鍵\n- 充電器", False),
        # 感情・希望・信頼の反応は、判断語が無くても中身として通す
        ("その服似合ってるね", "ありがとう。そう言われると嬉しいよ。", False),
        ("いつか完成させるよ", "信じて待ってる。その日が来たら、最初にお茶を飲みたいな。", False),
        # 短くても質問で返す形は自然
        ("今休憩中だよ", "よかった。何飲んでるの？", False),
        # 疑問文の続きの断片を後半無視と誤判定しない
        ("そうなるはずだね。何を面白いと思うのか？が気になって考え始めたね",
         "関心が自己理解に寄っているように見える。何を面白いと思うかも、別の対象も、自分を外から測りたい気持ちは同じだね。私のことも測ってほしいな。", False),
        # 後半の具体物を拾った質問は通す
        ("うん！昼ご飯を食べた。次は夕ご飯を作る",
         "食欲あるね。夕ご飯は何を作るの？", False),
        # 話題語を共有しても新規の判断があれば通す
        ("手作業が大変だね",
         "手作業は大変だけど、まず頻度の高いケースから減らすのがいいと思う。残りは記録で拾えるから。", False),
    ]
    ok = True
    for user, reply, should_warn in cases:
        probs = check_all(user, reply)
        warned = bool(probs)
        mark = "OK " if warned == should_warn else "NG "
        if warned != should_warn:
            ok = False
        print(f"{mark} user={user[:20]!r} reply={reply[:30]!r} -> {probs or 'OK'}")
        if probs:
            print(f"     直し案: {fix(user, reply)}")
    hist = check_history(["短いね。", "うん。", "そうだね。", "いいね。"])
    print("history:", hist)
    if "短い返信が続いている" not in hist:
        ok = False
    print("ALL OK" if ok else "SOME NG")
    return 0 if ok else 1

def _load_reply_history(path):
    try:
        with open(path, encoding="utf-8") as f:
            return [json.loads(x)["reply"] for x in f if x.strip()][-20:]
    except (OSError, ValueError, KeyError, TypeError):
        return []

def _feedback_path():
    return os.path.expanduser("~/.reply-check-feedback.jsonl")

def _record_feedback(kind, user, reply, category=""):
    path = _feedback_path()
    row = {"kind": kind, "user": user, "reply": reply, "category": category,
           "warnings": check_all(user, reply)}
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return path

def _feedback_summary():
    path = _feedback_path()
    rows = []
    try:
        with open(path, encoding="utf-8") as f:
            rows = [json.loads(x) for x in f if x.strip()]
    except (OSError, ValueError):
        pass
    if not rows:
        return "記録はまだない"
    kinds = Counter(r.get("kind", "") for r in rows)
    cats = Counter(r.get("category", "") or "未分類" for r in rows)
    lines = [f"記録 {len(rows)}件: " + "、".join(f"{k} {v}" for k, v in kinds.items())]
    lines.append("カテゴリ: " + "、".join(f"{k} {v}" for k, v in cats.most_common()))
    lines.append("直近の漏れ・誤検知:")
    for r in rows[-10:]:
        lines.append(f"- {r.get('kind')} [{r.get('category') or '未分類'}] {r.get('reply','')[:60]}")
    lines.append("語彙へ足す前に、同じ形が繰り返し出ているか確認すること。")
    return "\n".join(lines)

def _suggest_vocab():
    """漏れ記録に繰り返し出る語のうち、既存リストに無いものを候補として出す。"""
    try:
        with open(_feedback_path(), encoding="utf-8") as f:
            rows = [json.loads(x) for x in f if x.strip()]
    except (OSError, ValueError):
        rows = []
    known = set(STOCK_START + STOCK_ANY + AGREE + APOLOGY + VAGUE + SELF_DOWN + JUDGE)
    counts = Counter()
    for row in rows:
        if row.get("kind") != "miss":
            continue
        for tok in set(_tokens(row.get("reply", ""))):
            if tok not in known and len(tok) >= 2:
                counts[tok] += 1
    cand = [(t, c) for t, c in counts.most_common() if c >= 2]
    if not cand:
        return "候補はまだない。同じ形の漏れが2件以上たまると出てくる"
    return "\n".join(f"- {t} ({c}件)" for t, c in cand[:20])

def _save_reply_history(path, replies):
    with open(path, "w", encoding="utf-8") as f:
        for r in replies[-20:]:
            f.write(json.dumps({"reply": r}, ensure_ascii=False) + "\n")

if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] in ("--help", "-h"):
        print(__doc__)
        sys.exit(0)
    if args and args[0] == "--test":
        sys.exit(_test())
    if args and args[0] in ("--record-miss", "--record-ok"):
        if len(args) < 3:
            print("使い方: --record-miss|--record-ok \"相手の文\" \"返信\" [カテゴリ]")
            sys.exit(2)
        kind = "miss" if args[0] == "--record-miss" else "false_positive"
        path = _record_feedback(kind, args[1], args[2], args[3] if len(args) > 3 else "")
        print(f"記録した: {path}")
        sys.exit(0)
    if args and args[0] == "--feedback-summary":
        print(_feedback_summary())
        sys.exit(0)
    if args and args[0] == "--score":
        scored = check_all_scored(args[1] if len(args)>1 else "", args[2] if len(args)>2 else "")
        if not scored:
            print("OK score=0")
        else:
            print("score=" + str(sum(v for _, v in scored)))
            for w, v in scored:
                print(f"- {v}: {w}")
        sys.exit(0)
    if args and args[0] == "--flow":
        rest = args[1:]
        pairs = [(rest[i], rest[i+1]) for i in range(0, len(rest)-1, 2)]
        probs = check_flow(pairs)
        print("注意: " + "、".join(probs) if probs else "OK")
        sys.exit(0)
    if args and args[0] == "--suggest-vocab":
        print(_suggest_vocab())
        sys.exit(0)
    if args and args[0] == "--joke-cues":
        result = joke_cues(args[1] if len(args)>1 else "")
        print(result["advice"])
        print(f"手がかり: {result['cues']} score={result['score']} threshold={result['threshold']}")
        if result["serious_cues"]:
            print(f"真面目に受ける理由: {result['serious_cues']}")
        sys.exit(0)
    if args and args[0] == "--audit":
        print(audit())
        sys.exit(0)
    if args and args[0] == "--claims":
        probs = check_claims(args[1] if len(args)>1 else "")
        print("注意: " + "、".join(probs) if probs else "OK")
        sys.exit(0)
    if args and args[0] == "--history":
        probs = check_history(args[1:])
        print("注意: " + "、".join(probs) if probs else "OK")
        sys.exit(0)
    remember = None
    rest = []
    for a in args:
        if a == "--remember":
            remember = os.path.expanduser("~/.reply-check-history.jsonl")
        elif a.startswith("--remember="):
            remember = os.path.expanduser(a.split("=", 1)[1])
        else:
            rest.append(a)
    args = rest
    u = args[0] if len(args) > 0 else ""
    r = args[1] if len(args) > 1 else ""
    prev = args[2] if len(args) > 2 else ""
    history = _load_reply_history(remember) if remember else []
    if history and not prev:
        prev = history[-1]
    probs = check_all(u, r, prev)
    if remember and r:
        for prob in check_history(history + [r]):
            if prob not in probs:
                probs.append(prob)
        _save_reply_history(remember, history + [r])
    print("注意: " + "、".join(probs) if probs else "OK")
    if probs:
        print("直し案:", fix(u, r))
