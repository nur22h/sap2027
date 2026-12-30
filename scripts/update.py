"""Reads lift status (Grand Hirafu) and weather warnings (JMA) and writes status.json in Korean."""
import datetime as dt, html, json, re, sys, unicodedata, urllib.request
import xml.etree.ElementTree as ET

JST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime.now(JST)
UA = 'sap2027-trip-page (personal, every 30 min)'
RAW = 'https://raw.githubusercontent.com/nur22h/sap2027/data/status.json'

STATE = {'運行中': '운행 중', '減速運転': '감속 운행', '運行待ち': '운행 대기', '待機調査中': '운행 대기', '待機調整中': '운행 대기',
         '運休/閉鎖中': '운휴/폐쇄', '運休': '일시 운휴', '閉鎖中': '폐쇄', '本日営業終了': '당일 영업 종료'}
LIFT = {'アンヌプリゴンドラ': '안누프리 곤돌라', 'ジャンボ第1クワッド': '안누프리 점보 제1쿼드',
        'ドリーム第1クワッド': '안누프리 드림 제1쿼드', 'ジャンボ第2ペア': '안누프리 점보 제2페어',
        'ジャンボ第3ペア': '안누프리 점보 제3페어', 'ジャンボ第4ペア': '안누프리 점보 제4페어',
        'エースゴンドラ': '히라후 에이스 곤돌라', 'キングゴンドラ': '히라후 킹 곤돌라',
        'エースファミリークワッド': '히라후 에이스 패밀리 쿼드', 'エース第3クワッド': '히라후 에이스 제3쿼드',
        'エース第4ペア': '히라후 에이스 제4페어', 'キング第3シックス': '히라후 킹 제3식스',
        'キング第4シングル': '히라후 킹 제4싱글', 'キングホリデーペア': '히라후 킹 홀리데이 페어',
        'スインギングモンキー': '히라후 스윙잉 몽키'}
COURSE = {'ファミリー': '패밀리', 'せんの木': '센노키', 'アルペン': '알펜', 'キング・エース連絡通路': '킹·에이스 연결로',
          '温泉沢': '온천자와', 'スーパー': '슈퍼', '初級者迂回路': '초급자 우회로', 'グリーン': '그린', 'フリコ': '후리코',
          '白樺': '시라카바', 'センター': '센터', 'ラージ': '라지', '高原': '고원', '望羊': '망양', '第2の壁': '제2의 벽',
          '国体': '국체', '粉雪': '분설', 'ホリデー': '홀리데이', '見晴': '미하라시', '林間': '린칸',
          'ジャンボ': '점보', 'ダイナミック': '다이내믹'}
WARN = {'暴風雪': '폭풍설', '暴風': '폭풍', '大雪': '대설', '風雪': '풍설', '強風': '강풍', '波浪': '풍랑', '高潮': '해일',
        '大雨': '호우', '洪水': '홍수', '雷': '번개', '濃霧': '짙은 안개', '乾燥': '건조', 'なだれ': '눈사태', '低温': '저온',
        '霜': '서리', '着氷': '착빙', '着雪': '착설', '融雪': '융설', '土砂災害': '산사태'}
QUALITY = {'粉雪': '파우더', '新雪': '신설', '圧雪': '압설', '締雪': '다져진 눈', '湿雪': '습설', 'ザラメ雪': '알갱이 눈'}

nfkc = lambda s: unicodedata.normalize('NFKC', html.unescape(s)).strip()


def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode('utf-8', 'replace')


def resort():
    s = get('https://www.grand-hirafu.jp/snow/status/')
    lifts, courses, seen = [], [], set()
    pat = r'data-kind="(lift|course)"[^>]*?data-status="([^"]*)"[^>]*>\s*<img[^>]*?alt="([^"]*)"'
    for kind, code, alt in re.findall(pat, s, re.S):
        alt = nfkc(alt)
        if kind == 'lift':
            state, _, name = alt.partition(':')
            name = re.sub(r'\(.*?\)', '', name).strip()
            ko = LIFT.get(name)
            if ko and ko not in seen:
                seen.add(ko)
                lifts.append({'name': ko, 'state': STATE.get(state.strip()) or {'OPA': '운행 중', 'OTS': '운행 대기', 'OSA': '감속 운행'}.get(code, '미확인'), 'raw': state.strip(), 'code': code})
        else:
            name = re.sub(r'^\d+\.\s*', '', alt)
            ko = COURSE.get(name) or COURSE.get(re.sub('コース$', '', name))
            if ko:
                state = '닫힘' if code == 'CLS' else '열림' if code.upper().startswith('OP') else '미확인'
                courses.append({'name': ko, 'state': state, 'code': code})
    if len(lifts) < 10 or len(courses) < 15:
        raise ValueError(f'page layout changed: {len(lifts)} lifts, {len(courses)} courses')
    cm = re.findall(r'data-snow-cm="(\d+)"', s)
    q = re.search(r'data-snow-quality>([^<]*)<', s)
    at = re.search(r'<time datetime="([^"]+)" data-snow-datetime', s)
    out = {'lifts': lifts, 'courses': courses, 'at': NOW.isoformat()}
    if len(cm) >= 3 and at:
        d = dt.datetime.fromisoformat(at.group(1))
        out['src'] = d.isoformat() if d.tzinfo else d.replace(tzinfo=JST).isoformat()
        quality = nfkc(q.group(1)) if q else ''
        out['snow'] = (f'24시간 신설 {cm[0]}cm, 정상 {cm[1]}cm, 하단 {cm[2]}cm, {QUALITY.get(quality, quality)}')
    return out


def warn_name(n):
    level = '특별경보' if '特別警報' in n else '경보' if '警報' in n else '주의보' if '注意報' in n else ''
    base = re.sub('特別警報|危険警報|警報|注意報', '', n)
    if '危険警報' in n:
        level = '위험경보'
    return f'{WARN.get(base, base)} {level}'.strip(), 0 if level == '주의보' else 1


def warnings():
    link = None
    for feed in ('extra', 'extra_l'):
        s = get(f'https://www.data.jma.go.jp/developer/xml/feed/{feed}.xml')
        found = re.findall(r'https://[^"<]*?/(\d{14})_\d+_VPWW54_016000\.xml', s)
        if found:
            stamp = max(found)
            link = re.search(rf'https://[^"<]*?/{stamp}_\d+_VPWW54_016000\.xml', s).group(0)
            break
    if not link:
        raise ValueError('no warning report in feed')
    root = ET.fromstring(get(link))
    tag = lambda e: e.tag.split('}')[-1]
    kids = lambda e, n: [c for c in e.iter() if tag(c) == n]
    areas = {'後志地方': '니세코 쪽', '石狩地方': '삿포로·치토세 쪽'}
    out = {}
    for item in kids(root, 'Item'):
        for a in [c for c in item if tag(c) == 'Area']:
            name = next((c.text for c in a if tag(c) == 'Name'), '')
            if name in areas:
                ks = out.setdefault(areas[name], [])
                for k in [c for c in item if tag(c) == 'Kind']:
                    n = next((c.text for c in k if tag(c) == 'Name'), None)
                    st = next((c.text for c in k if tag(c) == 'Status'), '')
                    if n and n not in ('解除', 'なし') and '解除' not in (st or '') and re.search('警報|注意報', n):
                        t, lv = warn_name(n)
                        if t not in [x['name'] for x in ks]:
                            ks.append({'name': t, 'severe': lv})
    if len(out) < 2:
        raise ValueError(f'areas missing: {list(out)}')
    report = next(e.text for e in root.iter() if tag(e) == 'ReportDateTime')
    return {'areas': [{'area': a, 'kinds': sorted(k, key=lambda x: -x['severe'])} for a, k in out.items()],
            'report': report, 'at': NOW.isoformat()}


def main():
    if NOW.date() > dt.date(2027, 1, 3):
        print('trip is over'); return
    try:
        data = json.loads(get(RAW))
    except Exception:
        data = {}
    errors = {}
    for key, fn in (('resort', resort), ('warn', warnings)):
        try:
            data[key] = fn()
        except Exception as e:      # keep the last good value with its own time
            errors[key] = f'{type(e).__name__}: {e}'[:200]
    data['ran'], data['errors'] = NOW.isoformat(), errors
    json.dump(data, open('status.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(errors or 'ok')


main()
