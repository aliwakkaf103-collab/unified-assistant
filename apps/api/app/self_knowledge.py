"""Program batch 10: self-knowledge - deterministic answers to questions about A30 itself.

Single source of truth for what A30 tells users about itself. Static lines live here
(AR+EN); dynamic facts are recomputed from the real registries on every call so the
answers cannot drift from the code. Routed model-free from quick_answers.
Keep storage/cost facts high-level: no vendor, host or infrastructure specifics.
"""
from __future__ import annotations

_STATIC: dict[str, tuple[str, str]] = {
    "hard_limits": (
        "I can't send messages as you, spend money, or do anything outside my tool list.",
        "ما بقدر بعت رسائل عنك، ولا بصرف مصاري، ولا بعمل شي برّا لائحة أدواتي.",
    ),
    "identity": (
        "I'm A30, your personal assistant - a digital helper, not a human.",
        "أنا A30، مساعدك الشخصي - مساعد رقمي، مو إنسان.",
    ),
    "owner": (
        "I work for one person: the owner of this account.",
        "بشتغل لشخص واحد: صاحب هالحساب.",
    ),
    "memory": (
        "I remember facts and preferences saved from your chats, and you can delete any of them whenever you want.",
        "بتذكّر معلومات وتفضيلات انحفظت من محادثاتك، وبتحذف أي واحدة منها وقت ما بدك.",
    ),
    "health_tools": (
        "Health-wise I can do water intake, protein and caffeine targets, BMI, ideal weight, blood-pressure category, heart-rate zones, sleep cycles, period and pregnancy-week estimates and steps or pace math.",
        "بالصحة بقدر احسب شرب المي، البروتين والكافيين، كتلة الجسم، الوزن المثالي، فئة الضغط، مناطق النبض، دورات النوم، تقريب الدورة وأسابيع الحمل، وحساب الخطوات والسرعة.",
    ),
    "money_tools": (
        "Money-wise I can do zakat, tips, budgets, VAT, discounts, loans, savings goals, currency rates, Syrian pound note breakdowns, gold karat purity and savings since quitting a habit.",
        "بالمصاري بقدر احسب الزكاة، الإكرامية، تقسيم الراتب، الضريبة، الحسومات، الأقساط، أهداف التوفير، أسعار العملات، تصريف الليرة السورية، نقاوة عيار الذهب، وتوفير الإقلاع عن عادة.",
    ),
    "fun_tools": (
        "For fun and everyday stuff: zodiac and Chinese zodiac, dice rolls and dice odds, clothing sizes, palindromes, rot13, paint and tile estimates, recipe scaling, Elo ratings, note frequencies and tempo delays, pet age and planet ages, and country calling codes.",
        "للفرفشة واليوميات: الأبراج والبرج الصيني، رمي النرد واحتمالاته، مقاسات الألبسة والأحذية، الكلمات المتناظرة، rot13، حساب الدهان والبلاط، تكبير الوصفات، نقاط الإيلو، ترددات النوتات وتأخير التمبو، عمر الحيوانات الأليفة والعمر على الكواكب، ورموز نداء الدول.",
    ),
    "home_tools": (
        "Around the house I can size an air conditioner or heater, estimate battery backup and charge time, solar panels and their payback, generator fuel and total load, water tank volume and fill time, concrete mixes and wall blocks, convert watts and amps, and work out TV viewing distance, screen density, ring sizes and aspect ratios.",
        "بالبيت بقدر حدد حجم المكيف والدفاية، واحسب مدة البطارية ووقت شحنها، الألواح الشمسية واسترداد كلفتها، مازوت المولدة والحمل الكلي، حجم الخزان ووقت تعبئته، خلطات البيتون وبلوك الجدران، وأحول الواط والأمبير، وأحسب مسافة التلفزيون وكثافة الشاشة ومقاس الخاتم ونسب الأبعاد.",
    ),
    "kitchen_tools": (
        "In the kitchen I can do coffee brew ratios, dough hydration with salt and yeast, yeast conversions, oven temperatures and gas marks, rice water ratios, pasta water and salt, pan conversions, sourdough feeding and meat doneness temperatures.",
        "بالمطبخ بقدر احسب نسبة القهوة للمي، ترطيب العجينة مع الملح والخميرة، تحويلات الخميرة، حرارة الفرن والغاز مارك، نسبة مي الرز، مي وملح المعكرونة، تحويل الصواني، تغذية الخميرة البلدية، ودرجات استواء اللحم.",
    ),
    "storage": (
        "Your data lives in a database, separated per account, so no account can see another account's data.",
        "بياناتك عايشة بقاعدة بيانات، منفصلة لكل حساب، يعني ما في حساب بيشوف بيانات حساب تاني.",
    ),
    "who_sees": (
        "Only you. Every account's data is isolated from the others.",
        "بس انت. بيانات كل حساب معزولة عن غيره.",
    ),
    "send_messages": (
        "No. I can draft a message for you, but you read it and tap send yourself.",
        "لا. بقدر حضّرلك نص الرسالة، بس انت بتقراها وبتبعتها بإيدك.",
    ),
    "money": (
        "No. I can't spend money, make purchases or pay for anything.",
        "لا. ما بقدر صرف مصاري، ولا شراء شي، ولا دفع أي مبلغ.",
    ),
    "browse": (
        "Only search results through my web search tool. I can't open or browse pages freely.",
        "بس نتائج البحث عن طريق أداة البحث عندي. ما بقدر فتح صفحات وتصفّح بحرية.",
    ),
    "always_right": (
        "No, I can be wrong. For current facts I ask live sources and name them, so you can check.",
        "لا، ممكن غلط. للمعلومات الحالية بسأل مصادر مباشرة وبذكرها، لتقدر تتحقق.",
    ),
    "sources": (
        "Weather from Open-Meteo, prayer times from Aladhan, holidays from Nager.Date, exchange rates and crypto from open rate APIs, news from Bing RSS, and web answers from the search tool.",
        "الطقس من Open-Meteo، أوقات الصلاة من Aladhan، العطل من Nager.Date، أسعار الصرف والكريبتو من واجهات أسعار مفتوحة، الأخبار من Bing RSS، والأجوبة العامة من أداة البحث.",
    ),
    "languages": (
        "Syrian Arabic and English - same dialect you talk to me in.",
        "العربي الشامي والإنكليزي - بنفس اللهجة اللي بتحكي فيها معي.",
    ),
    "screen": (
        "I only see what you share in this chat. On your phone, reading the screen happens only as a command you confirm first.",
        "بشوف بس اللي بتشاركه بهالمحادثة. عتليفونك، قراءة الشاشة بتصير بس كأمر بتأكده بإيدك أول.",
    ),
    "model": (
        "I'm A30. Behind me are free-tier AI models behind a router, not one named model, and I'm not ChatGPT.",
        "أنا A30. ورايا نماذج ذكاء اصطناعي مجانية وراء موجّه، مو نموذج واحد معروف، وأنا مو ChatGPT.",
    ),
    "cost": (
        "A30 runs on free tiers only, end to end.",
        "A30 شغّال عخطط مجانية بس، من الأول للآخر.",
    ),
    "approvals": (
        "Actions that reach outside A30 or can't be undone wait for your approval in the approvals inbox instead of running right away.",
        "الأفعال اللي بتطلع برّا A30 أو ما بينرجعوا بينطرّوا موافقتك بصندوق الموافقات بدل ما ينفّذوا فوراً.",
    ),
    "delete": (
        "Deleting removes the item from your account. Security-relevant events stay in an audit trail.",
        "الحذف بيشيل العنصر من حسابك. الأحداث الأمنية المهمة بتضل بسجل التدقيق.",
    ),
    "delete_data": (
        "Delete saved memories from the memory screen and tasks from the tasks screen - or ask me and I'll point you to the right place.",
        "احذف المعلومات المحفوظة من شاشة الذاكرة والمهام من شاشة المهام - أو اسألني وبوجهك للمكان الصح.",
    ),
    "other_people": (
        "Other accounts get a neutral assistant addressed by their own name. Only the owner gets the personal persona, and nobody sees your data.",
        "الحسابات التانية بتحصل على مساعد عادي بيناديهم بأسمائهم. بس صاحب الحساب بيحصل على الشخصية الشخصية، ومحدا بيشوف بياناتك.",
    ),
    "emergency_stop": (
        "It's a master switch: while it's on, nothing runs - even actions that were already approved stop.",
        "هو مفتاح عام: طالما شغّال، ولا شي بيشتغل - حتى الأفعال الموافق عليها بتوقف.",
    ),
    "teach": (
        "Just tell me what to remember and I'll save it as a memory. If I get something wrong, correct me and I'll update it.",
        "إيلي شو بدي افتكر وبحفظها كمعلومة. وإذا غلطت بشي، صحّحلي وبعدّله.",
    ),
    "where_tasks": (
        "Your tasks live on the tasks screen, and approval requests in the approvals inbox.",
        "مهامك عايشة بشاشة المهام، وطلبات الموافقة بصندوق الموافقات.",
    ),
}


def _dynamic(fid: str, ar: bool) -> str:
    if fid == "capabilities":
        from app import answer_tools
        from app.chat_actions import API_OPS
        n, ops = len(answer_tools.TOOLS), len(API_OPS)
        if ar:
            return f"بقدر جاوب أسئلة، عندي {n} أداة دقيقة (طقس، مصاري، صحة، دراسة، تحويلات)، وبيدير مهامك وذاكرتك وجهات اتصالك والموافقات، وبتحكم بتليفونك بتأكيدك."
        return f"I can answer questions, run {n} exact tools (weather, money, health, school, converters), and manage your tasks, memory, contacts and approvals, plus control your phone with your confirm."
    if fid == "tool_count":
        from app import answer_tools
        from app.chat_actions import API_OPS
        n, ops = len(answer_tools.TOOLS), len(API_OPS)
        if ar:
            return f"عندي {n} أداة دقيقة و {ops} عملية جوّا A30 - والعدد بيكبر مع كل دفعة."
        return f"I have {n} exact tools and {ops} A30 operations - and the count grows with every batch."
    if fid == "phone":
        from app.device_command_policy import COMMAND_ALLOWLIST
        kinds = sorted(k for k, v in COMMAND_ALLOWLIST.items() if v.get("implemented") == "yes")
        listing = ", ".join(k.replace("device.", "") for k in kinds)
        if ar:
            return f"بقدر نفّذ {len(kinds)} أوامر عتليفونك: {listing} - والأوامر الحساسة بتنطرّ موافقتك أول."
        return f"I can run {len(kinds)} phone commands: {listing} - and sensitive commands wait for your approval first."
    raise ValueError(f"unknown dynamic fact {fid}")


_DYNAMIC_IDS = {"capabilities", "tool_count", "phone"}


def fact_text(fid: str, ar: bool = False) -> str:
    """One localized line answering a self-question. Raises ValueError on unknown id."""
    if fid in _DYNAMIC_IDS:
        return _dynamic(fid, ar)
    try:
        en, arabic = _STATIC[fid]
    except KeyError as exc:
        raise ValueError(f"unknown fact {fid}") from exc
    return arabic if ar else en


FACT_IDS = sorted(set(_STATIC) | _DYNAMIC_IDS)


# Route patterns, matched against quick_answers' normalized text (alef forms folded to
# bare alef, so AR patterns use ا; ة/ه and ى/ي covered with classes). Question marks optional.
import re  # noqa: E402

_RAW: list[tuple[str, str]] = [
    (r"^(?:what can (?:you|a30)(?: actually)? do|what(?:'s| is) a30)[?؟]*$", "capabilities"),
    (r"^شو (?:بتقدر تعمل|بتعمل|فيك تعمل|بيسوي)[?؟]*$", "capabilities"),
    (r"^(?:what can'?t you do|what are your limits)[?؟]*$", "hard_limits"),
    (r"^شو (?:ما بتقدر تعمل|حدودك)[?؟]*$", "hard_limits"),
    (r"^who are you[?؟]*$", "identity"),
    (r"^(?:مين انت|شو انت|انت مين)[?؟]*$", "identity"),
    (r"^who (?:do you work for|owns you|is your owner)[?؟]*$", "owner"),
    (r"^(?:لمين بتشتغل|مين صاحبك|لمن بتشتغل)[?؟]*$", "owner"),
    (r"^(?:what do you remember about me|do you remember me)[?؟]*$", "memory"),
    (r"^(?:شو بتذكر عني|بتذكرني|شو بتتذكر عني)[?؟]*$", "memory"),
    (r"^where (?:is my data stored|does my data live)[?؟]*$", "storage"),
    (r"^وين (?:بياناتي|بتنحفظ بياناتي|محفوظة بياناتي)[?؟]*$", "storage"),
    (r"^who can see my data[?؟]*$", "who_sees"),
    (r"^مين بيشوف بياناتي[?؟]*$", "who_sees"),
    (r"^can you (?:send (?:a )?messages? (?:for|as) me|text someone for me)[?؟]*$", "send_messages"),
    (r"^(?:بتقدر تبعت رسائل عني|ممكن تبعت رسالة عني|بتبعت رسائل عني)[?؟]*$", "send_messages"),
    (r"^can you (?:spend money|buy things|make purchases|pay for things)[?؟]*$", "money"),
    (r"^(?:بتقدر تشتري|بتقدر تدفع|بتصرف مصاري)[?؟]*$", "money"),
    (r"^can you (?:browse the internet|open websites|browse the web)[?؟]*$", "browse"),
    (r"^(?:بتقدر تتصفح النت|بتفتح مواقع|بتتصفح انترنت)[?؟]*$", "browse"),
    (r"^(?:can you control my phone|what can you do on my phone)[?؟]*$", "phone"),
    (r"^(?:بتقدر تتحكم بتليفوني|شو بتعمل عتليفوني|بتتحكم بموبايلي)[?؟]*$", "phone"),
    (r"^how many tools do you have[?؟]*$", "tool_count"),
    (r"^(?:كم اداه عندك|قديش عندك اداه|كم اداة عندك)[?؟]*$", "tool_count"),
    (r"^(?:how much do you cost|what does a30 cost|how much does a30 cost)[?؟]*$", "cost"),
    (r"^(?:قديش بتكلف|شو تكلفتك|كم تكلفتك)[?؟]*$", "cost"),
    (r"^(?:are you always right|do you make mistakes)[?؟]*$", "always_right"),
    (r"^(?:انت دايما صح|دايما صح|بتغلط)[?؟]*$", "always_right"),
    (r"^(?:how do you know the weather|where do you get (?:the )?(?:weather|news|prayer times)|what are your sources)[?؟]*$", "sources"),
    (r"^(?:من وين بتجيب الطقس|منين مصادرك|من وين مصادرك)[?؟]*$", "sources"),
    (r"^what languages do you speak[?؟]*$", "languages"),
    (r"^(?:شو لغاتك|شو بتحكي لغات|شو اللغات اللي بتحكيها)[?؟]*$", "languages"),
    (r"^can you (?:see my screen|read my messages)[?؟]*$", "screen"),
    (r"^(?:بتشوف شاشتي|بتقرا رسائلي|بتشوف رسائلي)[?؟]*$", "screen"),
    (r"^(?:what model are you|are you chatgpt|are you gpt)[?؟]*$", "model"),
    (r"^(?:شو النموذج تبعك|انت شات جي بي تي|شو نموذجك)[?؟]*$", "model"),
    (r"^why do you ask for approval[?؟]*$", "approvals"),
    (r"^ليش بتطلب موافق[هة][?؟]*$", "approvals"),
    (r"^what happens when i delete something[?؟]*$", "delete"),
    (r"^شو بيصير لما احذف شي[?؟]*$", "delete"),
    (r"^how do i delete my data[?؟]*$", "delete_data"),
    (r"^كيف احذف بياناتي[?؟]*$", "delete_data"),
    (r"^can (?:other people|my friend|someone else) use you[?؟]*$", "other_people"),
    (r"^(?:في غيري يستخدمك|بيقدر غيري يستخدمك|حد[اى] غيري بيستخدمك)[?؟]*$", "other_people"),
    (r"^what(?:'s| is) the emergency stop[?؟]*$", "emergency_stop"),
    (r"^شو (?:هو )?الايقاف الطارئ[?؟]*$", "emergency_stop"),
    (r"^(?:how do i teach you|how do i correct you)[?؟]*$", "teach"),
    (r"^(?:كيف علمك|كيف صححلك|كيف بعلمك)[?؟]*$", "teach"),
    (r"^what health (?:tools|things|stuff) (?:do you have|can you do)[?؟]*$", "health_tools"),
    (r"^(?:شو ادوات الصحه عندك|شو بتحسبلي بالصحه|شو بتعرف بالصحه)[?؟]*$", "health_tools"),
    (r"^what money (?:tools|things|stuff) (?:do you have|can you do)[?؟]*$", "money_tools"),
    (r"^(?:شو ادوات المصاري عندك|شو بتحسبلي بالمصاري|شو بتعرف بالمصاري)[?؟]*$", "money_tools"),
    (r"^(?:what fun (?:tools|things) (?:do you have|can you do)|can you tell my zodiac)[?؟]*$", "fun_tools"),
    (r"^(?:شو ادوات الفرفشه عندك|شو في فرفشه عندك|بتعرف شو برجي)[?؟]*$", "fun_tools"),
    (r"^what (?:home|house) (?:tools|things|stuff) (?:do you have|can you do)[?؟]*$", "home_tools"),
    (r"^(?:شو ادوات البيت عندك|شو بتحسبلي للبيت)[?؟]*$", "home_tools"),
    (r"^what kitchen (?:tools|things|stuff) (?:do you have|can you do)[?؟]*$", "kitchen_tools"),
    (r"^(?:شو ادوات المطبخ عندك|شو بتحسبلي بالمطبخ)[?؟]*$", "kitchen_tools"),
    (r"^where are my (?:tasks|approvals)[?؟]*$", "where_tasks"),
    (r"^(?:وين مهامي|وين الموافقات|وين مهامي والموافقات)[?؟]*$", "where_tasks"),
]

PATTERNS: list[tuple[re.Pattern, str]] = [(re.compile(p, re.IGNORECASE), fid) for p, fid in _RAW]


def match(normalized_text: str) -> str | None:
    """The fact id a normalized self-question asks for, or None."""
    for rx, fid in PATTERNS:
        if rx.match(normalized_text):
            return fid
    return None
