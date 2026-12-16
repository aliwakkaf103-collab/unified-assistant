"""Regenerate or verify the Arabic catalog ledger, without app imports or network access."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

if __package__:
    from .catalog_historical_roster import HISTORICAL_BATCHES
    from .check_catalog_ledger import _time, source_link, summarize_runs, validate
else:
    from catalog_historical_roster import HISTORICAL_BATCHES
    from check_catalog_ledger import _time, source_link, summarize_runs, validate

_ROOT=Path(__file__).resolve().parents[1]/'docs/integrations'
PENDING_AR={
'rocket-launches':'ما رجع إطلاق قادم مؤكد، ومراجعة نقطة الطلب رجّعت HTTP 403.',
'spaceflight-news':'المصدر رجّع HTTP 403 بطلب العيّنة.',
'emoji-random':'المصدر رجّع HTTP 403 بطلب العيّنة.',
'opendota-player':'المصدر رجّع HTTP 403 بطلب الملف العام.',
'dns-record':'استعلامات شبكية عن نطاقات خارج هالنطاق.',
'osv-vulnerability':'مسار بيانات ثغرات خارج هالدفعة.',
'cve-record':'مسار بيانات ثغرات خارج هالدفعة.',
'nvd-cve':'مسار بيانات ثغرات خارج هالدفعة.',
'mac-vendor':'مُعرّف جهاز؛ ما تم إرسال أي عنوان جهاز.',
'minecraft-server':'استعلامات شبكية عن خوادم المستخدمين خارج هالنطاق.',
'pwned-password-check':'مسار مرتبط بكلمات السر؛ بقي مطفّى وما تم إرسال أي طلب.',
'ip-lookup':'استعلام ممكن يشارك عنوان شبكة؛ بقي مطفّى.',
'pubchem-compound':'يحتاج تحديد نطاق سجل كيميائي مرجعي غير حساس أولاً.',
'uniprot-protein':'يحتاج حصر بالاستخدام المرجعي غير الحساس؛ ما تم تشغيله.',
'pdb-structure':'يحتاج حصر بالاستخدام المرجعي غير الحساس؛ ما تم تشغيله.',
'advice-slip':'نصائح خارجية غير مراجعة؛ ما انعرضت كنصيحة من المساعد.',
'name-age-estimate':'بيرسل اسم لخدمة تقدير العمر؛ ما تفعل.',
'translation-mymemory':'بيرسل نص المستخدم لخدمة ترجمة خارجية؛ ما تفعل.',
}

REFERENCE_AR={
'boc-usd-cad':'سعر USD/CAD المرجعي من بنك كندا', 'bcb-selic-daily':'معدل Selic اليومي من البنك المركزي البرازيلي', 'us-treasury-debt':'الدين المنشور من وزارة الخزانة الأميركية',
'uk-act-metadata':'عنوان وتاريخ إقرار قانون بريطاني برقمه', 'jma-tokyo-forecast':'مقتطف نشرة طوكيو اليابانية مع وقت الإصدار', 'norges-bank-usd-nok':'سعر USD/NOK المرجعي من بنك النرويج',
'eccc-toronto-observation':'رصد محطة طقس تورونتو مع وقت القياس', 'dnb-record':'عنوان وبيانات فهرسة من المكتبة الوطنية الألمانية',
'canada-bill-metadata':'عنوان ومرحلة مشروع قانون بالبرلمان الكندي', 'noaa-kp-observation':'تقدير NOAA لمؤشر Kp العالمي مع توقيته',
'ipma-lisbon-forecast':'نشرة لشبونة الرسمية لليوم المحدد', 'un-sdg-goal':'عنوان هدف التنمية المستدامة الأممي برقمه', 'bis-us-policy-midpoint':'منتصف نطاق الفائدة الأميركية بسجل BIS وتاريخ القيمة',
'imf-germany-real-gdp':'نمو الناتج الحقيقي التاريخي لألمانيا حسب صندوق النقد', 'eu-language-record':'اسم لغة برمزها من قاموس هيئات الاتحاد الأوروبي', 'scb-population-table':'فهرس جدول سكان السويد والفترة المتاحة',
'rba-aud-usd':'سعر إرشادي للدولار الأسترالي من بنك الاحتياط', 'crates-release':'رقم إصدار حزمة رست ورخصته من السجل', 'deezer-album':'سجل ألبوم ديزر برقمه وعنوانه وتاريخ صدوره',
'hubeau-station':'محطة رصد نهر بفرنسا بالرقم وحالة السجل', 'apple-us-album':'عنوان وتاريخ ألبوم من سجل آبل الأميركي', 'cran-package':'إصدار ورخصة حزمة R من فهرس CRAN',
'germany-2025-turnout':'المشاركة النهائية بانتخابات ألمانيا 2025 من المصدر الرسمي', 'tna-magna-carta':'سجل ماغنا كارتا لعام 1297 بالأرشيف البريطاني', 'conda-forge-release':'رخصة إصدار محدد بسجل conda-forge',
'stackoverflow-site-stats':'إجمالي عدد الأسئلة والأجوبة على Stack Overflow', 'osm-library-tag-count':'عدد عناصر الخريطة الموسومة كمكتبة على OpenStreetMap',
'noaa-mauna-loa-co2':'متوسط ثاني أكسيد الكربون الشهري بسلسلة مونا لوا', 'swiss-bln-layer':'طبقة فهرس المناظر والمعالم الطبيعية السويسرية', 'who-basic-water-indicator':'الاسم الرسمي لمؤشر خدمات مياه الشرب الأساسية من منظمة الصحة',
'ssb-population-table':'فهرس جدول السكان بالنرويج والسنوات المتاحة', 'poland-territorial-subject':'بند التقسيمات الإقليمية بفهرس إحصاءات بولندا',
'energy-star-fridge':'بيانات ثلاجة واستهلاكها السنوي بسجل إنرجي ستار', 'cpsc-recall-id':'عنوان وتاريخ إشعار استدعاء رسمي لمنتج برقمه', 'nsf-museum-education-award':'عنوان وتاريخ منحة تعليم محددة لمتحف سميثسونيان',
'bbc-programme':'عنوان ونوع برنامج برقمه في فهرس بي بي سي', 'openf1-british-meeting-2023':'تاريخ لقاء سباق بريطانيا 2023 من فهرس OpenF1',
'era5-catalog-entry':'عنوان مجموعة ERA5 المناخية من فهرس كوبرنيكوس', 'fuji-elevation-grid':'تقدير ارتفاع شبكي عند نقطة عامة على جبل فوجي', 'fema-harvey-archive':'إعلان تكساس المؤرّخ عن هارفي من أرشيف FEMA',
'usno-full-moon-month':'مواعيد البدر الفلكية لشهر محدد بالتوقيت العالمي', 'bnf-record':'عنوان كتاب بمعرّفه من فهرس المكتبة الوطنية الفرنسية', 'gutenberg-ebook':'عنوان كتاب برقم فهرس مشروع غوتنبرغ',
'sep-classical-logic':'مرجع المنطق الكلاسيكي في موسوعة ستانفورد', 'mathworld-pythagorean-title':'مرجع نظرية فيثاغورس في ماث وورلد', 'zurich-hb-catalog':'معرّف محطة زيورخ الرئيسية بالسجل العام',
'osf-education-project':'عنوان مشروع تعليمي عن العلم المفتوح من OSF', 'zenodo-scipy-reference':'مرجع إصدار SciPy محدد من زينودو', 'swh-scipy-origin':'مرجع أصل SciPy من أرشيف Software Heritage',
'steam-portal2-metadata':'عنوان ومعرّف لعبة بورتال 2 في فهرس ستيم', 'radio-browser-world-service':'سجل إذاعة بي بي سي العالمية بالدليل المجتمعي، بدون بث',
'eso-orion-archive':'عنوان سجل صورة سديم الجبار بالأشعة تحت الحمراء من ESO', 'noirlab-orion-visible':'عنوان سجل صورة سديم الجبار بالضوء المرئي من NOIRLab', 'mit-linear-algebra-archive':'مرجع أرشيف مقرر الجبر الخطي في MIT',
'ine-spain-cpi-dec-2025':'القيمة النهائية لمؤشر أسعار المستهلك في إسبانيا لديسمبر 2025، مو نسبة تضخم', 'inegi-cpi-reference':'صفحة المؤشر المرجعية الرسمية من INEGI بالمكسيك، بدون أرقام حالية', 'eia-solar-reference':'مرجع تعليمي للطاقة الشمسية من إدارة معلومات الطاقة الأميركية',
'alexandria-manuscripts-center':'صفحة مركز المخطوطات في مكتبة الإسكندرية، بدون دوام أو زيارة', 'louvre-arch-tile-record':'عنوان السجل المحدد لبلاطة مزخرفة من مجموعة اللوفر', 'greenwich-meridian-reference':'مرجع المتحف البحري الملكي عن خط غرينتش التاريخي، بدون تحديد موقع',
'git-status-reference':'مرجع أمر git status من موقع Git، بدون تنفيذ', 'postgresql-19-numeric-types':'توثيق الأنواع الرقمية ببوستغرس 19', 'sqlite-official-overview':'الصفحة التعريفية الرسمية لمشروع SQLite',
'byu-arabic-corpus-reference':'صفحة مدونة العربية لجامعة بريغهام يونغ، بدون إرسال نص للبحث', 'aljazeera-arabic-grammar-reference':'صفحة القواعد في موقع الجزيرة لتعلّم العربية', 'siwar-arabic-lexicon-reference':'مرجع مبادرة سوار للمعاجم بمجمع الملك سلمان، بدون استعلام عن كلمات',
'chicago-park-boundaries-catalog':'فهرس بيانات حدود حدائق شيكاغو الرسمي، بدون تحميل الخرائط', 'seattle-library-checkouts-catalog':'فهرس مجموعة إعارات مكتبة سياتل، بدون قراءة سجلات الإعارة', 'baltimore-tree-canopy-catalog':'مرجع مجموعة الغطاء الشجري على مستوى مناطق بالتيمور، بدون أرقام حالية',
'boston-public-library-catalog':'فهرس مجموعة بيانات مكتبات بوسطن العامة، بدون ساعات الدوام', 'paris-lending-library-catalog':'فهرس مجموعات مكتبات الإعارة التابعة لمدينة باريس، بدون بحث عن كتب', 'toronto-library-branch-catalog':'فهرس بيانات فروع مكتبة تورونتو، بدون قراءة سجلات الفروع',
'dublin-city-libraries-catalog':'فهرس مجموعة مكتبات بلدية دبلن، بدون قراءة ساعات الفروع أو جهات الاتصال', 'barcelona-museum-data-catalog':'فهرس بيانات متاحف ومعارض برشلونة، بدون تحميل الصفوف أو تحقق من التذاكر',
'mdn-html-dir-reference':'مرجع خاصية اتجاه النص في HTML من MDN، بدون تنفيذ أمثلة', 'whisper-tiny-public-catalog':'سجل نموذج ويسبر تايني للتعرّف على الكلام، بدون تحميل أو تشغيل',
'waterloo-open-math-reference':'مرجع الرياضيات المفتوح من جامعة واترلو، بدون تسجيل أو فتح المحتوى', 'matplotlib-histogram-reference':'توثيق المدرج التكراري بإصدار ماتبلوتليب 3.11.2، بدون تنفيذ أمثلة',
'pandas-series-mean-reference':'مرجع حساب المتوسط في بانداز 3.1.2، بدون إرسال بيانات', 'vega-lite-aggregation-reference':'مرجع تجميع البيانات في فيغا لايت، بدون إنشاء مخطط أو تنفيذ أمثلة',
'melbourne-garden-inventory-catalog':'فهرس جرد أحواض ملبورن لسنة 2024 من المدينة، بدون إحداثيات', 'metoffice-haduk-grid-reference':'مرجع أرشيف بيانات المناخ HadUK-Grid من مكتب الأرصاد البريطاني، مو توقع طقس حالي',
'montevideo-cultural-spaces-catalog':'فهرس المساحات الثقافية لبلدية مونتيفيديو، بدون عناوين أو دوام', 'chile-digital-library-reference':'صفحة مرجعية للمكتبة الرقمية العامة في تشيلي، بدون تسجيل أو استعارة', 'cartagena-museum-network-catalog':'فهرس مجموعة شبكة متاحف قرطاجنة في كولومبيا، بدون عناوين أو مواعيد',
}

# These explanations were reviewed against the recorded latest full-repeat results.
# If a result changes, update its plain-language explanation from the new evidence.
REPEAT_AR={
    'musicbrainz-artist':('MusicBrainz',None,'ناجح سابقاً. تعذّر بالموجة 16، نجح من جديد بالموجة 17 و19، وتعذّر بالموجتين 20 و21. نجح بآخر فحص.'),
    'aviation-metar':('METAR للمطار OSDI',None,'ناجح بفحوص سابقة. تعذّر بالموجتين 21 و24، ونجح بآخر فحص.'),
    'worms-species':('WoRMS',('transport',None),'تعذّر بالموجة 18 ورجع ردّ بالموجة 19. آخر فحص سجل مشكلة اتصال بدون سبب مؤكد.'),
    'metacpan-release':('MetaCPAN',None,'تعذّر بالموجة 13؛ رجع بالموجة 14 ونجح بآخر فحص.'),
    'tfl-status':('TfL',None,'تعذّر بفحص مستقل سابق رغم نجاح اختبار المحاكاة، ونجح بآخر فحص.'),
    'celestrak-tle':('CelesTrak',('http_status',403),'ناجح سابقاً، وطلب المراجعة الأخير رجّع HTTP 403. ما أعدنا الطلب.'),
    'nasa-asteroid-approaches':('اقتراب الكويكبات NASA/JPL',('http_status',502),'ناجح سابقاً، والطلب الأخير رجّع HTTP 502.'),
    'eu-language-record':('سجل اللغات الأوروبي',('transport',None),'ناجح بفحص موجّه سابقاً؛ آخر إعادة فحص سجّلت مشكلة اتصال، والسبب غير معروف.'),
}


def read(path: Path):
    return json.loads(path.read_text(encoding='utf-8'))


def render(current: dict, evidence_name: str, fixtures: dict, baseline: dict, blocked_urls: dict) -> str:
    if fixtures.get('evidence')!=evidence_name:
        raise ValueError('The local fixture counts refer to a different evidence file.')
    if not evidence_name.startswith('recovery-wave') or not evidence_name.endswith('-evidence.json') or Path(evidence_name).name!=evidence_name:
        raise ValueError('Use the named recovery evidence file, not an external path or URL.')
    roster={slug:batch for batch,group in enumerate(HISTORICAL_BATCHES,start=1) for slug in group}
    rows={r['slug']:r for r in current['upstream_checks']}
    historical={k for k,r in rows.items() if r['previous_checkpoint']=='restored'}
    pending={r['slug']:r for r in current['historical_pending']}
    new=rows.keys()-historical
    misses={k for k,r in rows.items() if r['current_upstream_check']!='verified'}
    if pending.keys()!=PENDING_AR.keys() or new!=REFERENCE_AR.keys():
        raise ValueError('Update the reviewed Arabic labels for changed pending or new identities.')
    if misses-REPEAT_AR.keys():
        raise ValueError('Add an Arabic caveat for each unavailable result in the last repeat.')
    caveats=[]
    for k,(label,expect,note) in REPEAT_AR.items():
        row=rows[k]
        diagnostic=row.get('diagnostic') or {}
        got=(diagnostic.get('code'),diagnostic.get('http_status')) if k in misses else None
        if got!=expect:
            raise ValueError(f'Review the changed upstream caveat for {k}.')
        caveats.append(f'| {label} | {note} |')
    repeat_text='\n'.join(caveats)
    n_historical,n_original,n_pending,n_new=len(historical),len(roster),len(pending),len(new)
    batch_sizes=Counter(roster.values())
    batch_restored=Counter(roster[k] for k in historical)
    summaries=[f'{batch_restored[k]}/{batch_sizes[k]}' for k in sorted(batch_sizes)]
    batch_summary=f'{summaries[0]} من كل قائمة' if len(set(summaries))==1 else ' و'.join(summaries)
    runs=summarize_runs(current)
    when=_time(current['checked_at_utc'])
    full_when=_time(current.get('last_full_repeat_at_utc',current['checked_at_utc']))
    latest_note=f"لـ{len(current['checked_example_ids'])} إضافات بفحص محدد." if current['latest_run_mode']=='selected_examples' else 'بفحص شامل.'
    mcp,skills=current['mcp_registry_snapshot'],current['skills']
    if any(mcp[k]!=0 for k in ('external_verified','external_activated')) or skills['installed_or_executed_from_archive']!=0:
        raise ValueError('Review the ledger scope before reporting any MCP or archived skill activation.')
    if any(type(fixtures[k]) is not int or fixtures[k]<1 for k in ('focused_tests','acceptance_scenarios','api_operations')):
        raise ValueError('Local verification counts need positive integers.')
    ledger=f'''# سجل الاسترجاع الموحّد: A30 + Korona

آخر دفعة مضمّنة بسجل التحقّق: **{when} بتوقيت دمشق**، {latest_note} آخر فحص شامل: **{full_when} بتوقيت دمشق**. قاعدة الكود: `b653662`. هاد ملف واحد بيجمع نتائج الدفعات بدل التحديثات المتفرقة.

## الوضع الحالي

| البند | النتيجة |
|---|---|
| مسترجَع من القائمتين الأصليتين | **{n_historical} من أصل {n_original}**: {batch_summary} |
| باقي من المية الأصلية | **{n_pending}**، مذكورين بالاسم والسبب أدناه، وبيضلّوا موقوفين حتى لو انضاف معرّف منهم بالغلط على قائمة التفعيل |
| جديد خارج الأصل | **{n_new}**، منفصلين عن رقم الاسترجاع |
| آخر فحص شامل | **{runs['full_historical_passed']}/{runs['full_historical_total']} مسترجَع + {runs['full_new_passed']}/{runs['full_new_total']} جديد**. {runs['full_passed']} من أصل {runs['full_total']} بالفحص الشامل. |
| فحوص بعده | **{runs['selected']}** إضافة ناجحة في **{runs['selected_runs']}** فحوص محددة. |
| التحقق المحلي | **{fixtures['focused_tests']} اختبار مركّز + {fixtures['acceptance_scenarios']} سيناريو ويب وتلغرام تجريبي**. مرجع واجهات التطبيق مطابق لـ{fixtures['api_operations']} عملية. |
| الإنتاج | **صفر تفعيل أو نشر أو رفع**. لا تشغيل لبوت الإنتاج ولا لموصّلات خارجية. |
| MCP والمهارات | **{mcp['cataloged_reference_only']:,}** مدخل MCP مرجعي و**{skills['reference_only_staged']}** مسودة مهارة مرجعية. صفر موصّلات MCP خارجية مفحوصة أو مفعّلة، وصفر تشغيل للمهارات من الأرشيف. |

"مسترجَع" يعني إن مثال التكامل نجح فعلاً مع مصدره على هالنسخة في فحص موثّق. ما بيعني إن المصدر متاح دائماً أو إن التكامل شغّال عند المستخدمين. فحص تلغرام والويب استخدم حسابات وبيانات تجريبية.

الإضافات الجديدة الـ{n_new} إلها أمثلة مجرّبة بالعربي والإنكليزي. دليل الأمثلة بيعرض بس المصادر المفعّلة، صفحة صفحة أو بمعرّف مصدر محدد. فيك تسأل "شو المصادر العامة المتاحة؟"، ورقم الصفحة بيشتغل كمان بالأرقام العربية مثل ٢. كل مثال بيظهر معه معرّف المصدر. للمصادر المسترجعة، في قسم منفصل: "شو أمثلة المصادر اللي رجعت؟". بيعرض أمثلة المصادر المفعّلة فقط، وبينبّه إذا بعض الأوامر بالإنكليزي. فتح الدليل أو كتابة معرّف غير صالح ما بيعمل اتصال خارجي أو تفعيل. فحصنا كمان بصيغة سورية طبيعية إن الرسالة المحوّلة ما بتشغّل طلب، وإن نتيجة المصدر بتضل منسوبة إله حتى بتصدير المحادثة، بدون ما تنقرأ لاحقاً كتعليمات.

## شو تعذّر خلال إعادة الفحص؟

| المصدر | آخر نتيجة وسجل التذبذب |
|---|---|
{repeat_text}

تشخيص مصادر البيانات بيسجل رمز المشكلة بس بدون محتوى الردّ الخارجي، حتى يميّز ضعف الاتصال عن الردّ اللي ما اجتاز التحقق. إضافة معرّف جديد لنفس مضيف مصدر محسوب ما بتزيد العدد، والقائمتين الأصليتين بيضلّوا بمعرّفاتهم. في فحص محلي للسجل نفسه بيتأكد من الأعداد والأسماء وروابط المصادر وأن فحص مجموعة صغيرة ما ينحسب فحص شامل.

صار في طريقة واحدة لإعادة فحوص المشروع المحلية بإعدادات تجريبية من غير بيانات دخول أو مزودات إنتاج. المرشّح الآيسلندي ردّ HTTP 429، فما اتفعّل ولا انحسب ضمن الجداد وتوقّفنا عن إعادة طلبه.

الفحص الشامل للمستودع مو مكتمل: النسخة الأساسية نفسها ما بتسمح بجمع 3 مجموعات اختبار Android/بنية المستودع. وفحص منفصل لمرجع النصوص العربية كشف فرق موجود أصلاً بين مستند المراجعة والنص الحالي، بدون تعديل أي نص. اختبار إعادة تشغيل تلغرام مع قاعدة بيانات وRedis ما اشتغل بهالجولة؛ سيناريوهات تلغرام المذكورة أعلاه محلية وتجريبية.

## الـ{n_new} الجداد، خارج رقم الـ{n_historical}

وقت الفحوص المحددة بالجدول بتوقيت دمشق.

| الوظيفة | المعرّف | طلب مصدر العيّنة | النتيجة |
|---|---|---|---|
'''

    for key,desc in REFERENCE_AR.items():
        row=rows[key]
        if key in misses:
            result='نجح سابقاً؛ تعذّر الآن'
        elif row['verification_run']=='selected_examples':
            result=f"نجح، فحص محدد {_time(row['checked_at_utc'])}"
        else:
            result='نجح، فحص شامل'
        ledger+=f"| {desc} | `{key}` | [المصدر]({source_link(row['source_urls'][0])}) | {result} |\n"
    ledger+=f'\n## الـ{n_pending} اللي لسا ما رجعوا\n\n| المعرّف الأصلي | القائمة | السبب المحدد |\n|---|---|---|\n'
    for key,row in sorted(pending.items(),key=lambda pair:(pair[1]['batch'],pair[0])):
        reason=PENDING_AR[key]+(f' [طلب المصدر]({blocked_urls[key]})' if key in blocked_urls else '')
        ledger+=f"| `{key}` | {row['batch']} | {reason} |\n"
    ledger+=f'\n## تدقيق الـ{n_historical} المسترجَعين واحد واحد\n\nالجدول بيحافظ على معرّف كل تكامل كما ورد بالقائمة الأصلية، وعلى رابط الطلب الفعلي، بدون بدائل. ما في أي صف مفعّل أو منشور على الإنتاج.\n'
    for batch in sorted(batch_sizes):
        ledger+=f'\n### القائمة {batch}، {batch_restored[batch]} من أصل {batch_sizes[batch]}\n\n| المصدر | المعرّف الأصلي | نتيجة آخر فحص شامل | المصدر |\n|---|---|---|---|\n'
        for key in sorted(historical):
            if roster[key]!=batch:
                continue
            row=rows[key]
            result='نجح' if key not in misses else 'نجح سابقاً؛ تعذّر الآن'
            ledger+=f"| {row['label']} | `{key}` | {result} | [طلب العيّنة]({source_link(row['source_urls'][0])}) |\n"
    ledger+=f"\n## مصدر الأرقام\n\nنتائج الفحص الآلي موجودة مع المشروع في `docs/integrations/{evidence_name}`، والسجل الأول اللي فصل أسباب كل عنصر معلّق في `docs/integrations/RECOVERY_WAVE17_AR.md`. [سجل MCP الرسمي]({mcp['source']}) مصدر الفهرس فقط، مو دليل تفعيل. فحص فهرس MCP وملف مسودات المهارات المحفوظين محلي، وما بيشغّل موصّل أو مهارة.\n"
    validate(current,ledger,baseline['historical_pending'])
    return ledger


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence',type=Path,required=True)
    parser.add_argument('--fixtures',type=Path,default=_ROOT/'catalog-local-verification.json')
    parser.add_argument('--check',type=Path)
    args=parser.parse_args()
    try:
        source=read(_ROOT/'recovery-wave16-evidence.json')['review_checks']['historical_pending_403']
        source['rocket-launches']='https://ll.thespacedevs.com/2.2.0/launch/upcoming/?limit=5'
        ledger=render(read(args.evidence),args.evidence.name,read(args.fixtures),read(_ROOT/'recovery-wave17-evidence.json'),source)
        if args.check:
            if args.check.read_text(encoding='utf-8')!=ledger:
                raise ValueError('The saved Arabic ledger differs from the reviewed rendering.')
        else:
            print(ledger,end='')
    except (KeyError,ValueError,TypeError,OSError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
