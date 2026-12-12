"""기사와 영상 제목에 분야와 회사 이름표를 붙인다. 정해 둔 단어 규칙이라 같은 제목은 늘 같은 결과가 나온다.

잘못 붙는 경우가 보이면 아래 단어 목록을 고치고 tests/test_classify.py에 예를 더한다.
"""

import re


def words(english, korean):
    """영어는 낱말 단위로, 한국어는 글자가 들어 있으면 찾는다."""
    return re.compile(rf"(?<![a-z0-9])(?:{english})(?![a-z0-9])|{korean}", re.IGNORECASE)


# 위에서부터 처음 맞는 분야 하나를 붙인다
FIELD_RULES = [
    ("정책·안전", words(
        r"laws?|bill|senator|congress|regulat\w*|lawsuit|sues?|court|ban(?:s|ned)?|moratorium|policy|safety|privacy|copyright|resigns?|warns?|warning about|out of human control|governments?",
        r"법안|규제|소송|법원|정책|안전|개인정보|저작권|정부|상원|의원")),
    ("반도체·인프라", words(
        r"chips?|semiconductors?|gpus?|nvidia|tsmc|amd|intel|hbm|foundry|data ?cent(?:er|re)s?|compute",
        r"반도체|칩|엔비디아|데이터 ?센터|파운드리|하이닉스")),
    ("로봇·기기", words(
        r"robots?|robotics|wearables?|gadgets?|glasses|devices?|self-driving|autonomous (?:cars?|vehicles?)|robotaxis?",
        r"로봇|웨어러블|기기|자율주행|안경")),
    ("투자·기업", words(
        r"raises?d?|valuation|funding|invest\w*|acquir\w*|merger|ipo|stocks?|shares|revenue|salary|billion\w*|startup",
        r"투자|인수|합병|상장|주가|매출|기업 ?가치|스타트업")),
    ("소프트웨어·도구", words(
        r"apps?|agents?|tools?|apis?|features?|software|coding|codex|chrome|email|browser|plugins?|integrat\w*|platforms?|build\w*|built|images?|workflows?|messenger|assistants?|chatgpt|gemini|claude|copilot",
        r"앱|도구|에이전트|기능|코딩|브라우저|워크플로|비서|챗GPT|제미나이|클로드")),
    ("모델·연구", words(
        r"models?|research\w*|benchmarks?|training|reasoning|science|scientists?|paper|lab|\w*gemma|llms?",
        r"모델|연구|학습|추론|과학|논문")),
]
OTHER = "기타"
FIELDS = [name for name, _ in FIELD_RULES] + [OTHER]

# 검색창에 흔히 치는 다른 말
FIELD_ALIASES = {
    "정책·안전": "법 규제", "반도체·인프라": "칩 gpu chip", "로봇·기기": "robot 하드웨어",
    "투자·기업": "회사 돈 funding", "소프트웨어·도구": "툴 tool 앱 서비스", "모델·연구": "논문 model",
}

COMPANY_RULES = [
    ("OpenAI", words(r"openai|chatgpt|codex|sora|sam altman|brockman", r"오픈AI|오픈에이아이|챗GPT|올트먼"), "오픈AI 챗GPT"),
    ("Google", words(r"google|googlers|gemini|deepmind|nano banana|\w*gemma|waymo|hassabis", r"구글|제미나이|딥마인드|허사비스"), "구글 제미나이"),
    ("Anthropic", words(r"anthropic|claude|amodei", r"앤트로픽|앤스로픽|클로드|아모데이"), "앤트로픽 앤스로픽 클로드"),
    ("Microsoft", words(r"microsoft|copilot", r"마이크로소프트|코파일럿"), "마이크로소프트 코파일럿"),
    ("Meta", words(r"meta|muse|llama|instagram|whatsapp", r"메타|인스타그램"), "메타"),
    ("NVIDIA", words(r"nvidia|jensen huang", r"엔비디아|젠슨 황"), "엔비디아"),
    ("Apple", words(r"apple|iphones?|ios", r"애플|아이폰"), "애플 아이폰"),
    ("Amazon", words(r"amazon|aws", r"아마존"), "아마존"),
    ("Tesla·xAI", words(r"tesla|xai|grok|elon musk|spacex", r"테슬라|일론 머스크"), "테슬라 머스크 그록"),
    ("삼성", words(r"samsung", r"삼성"), "samsung"),
]
COMPANIES = [name for name, _, _ in COMPANY_RULES]


def classify(*texts):
    """제목들(원제, 번역, 채널 이름)을 받아 이름표와 검색에 쓸 글자를 돌려준다."""
    text = " ".join(part for part in texts if part)
    field = next((name for name, rule in FIELD_RULES if rule.search(text)), OTHER)
    companies = [name for name, rule, _ in COMPANY_RULES if rule.search(text)]
    aliases = [alias for name, _, alias in COMPANY_RULES if name in companies]
    search = " ".join([text, field, FIELD_ALIASES.get(field, ""), *companies, *aliases]).lower()
    return {"field": field, "companies": companies, "search": search}
