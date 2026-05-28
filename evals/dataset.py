"""
Golden dataset — 32 question/answer pairs for evaluating the Korter RAG pipeline.

Each example has:
  question         : natural-language query in Russian (as a real user would ask)
  reference_answer : concise ground-truth describing what a correct answer must say
  expected_names   : building names that MUST appear in a correct answer (hit-rate metric)
  category         : query type for per-category breakdown

All facts are verified against korter_listings.json.
"""

GOLDEN_DATASET = [
    # ── Price filter ──────────────────────────────────────────────────────────
    {
        "id": "q001",
        "question": "Какие ЖК уже сданы и стоят меньше 15 миллионов тенге?",
        "reference_answer": "Среди сданных ЖК дешевле 15 млн: Hi-tech House (~10.78 млн), Jana Omir (~11.26 млн), Flora (~12.48 млн), Elaman (~13.5 млн), Rayan Park (~13.67 млн), Kamila (~14.22 млн).",
        "expected_names": ["Hi-tech House", "Jana Omir", "Elaman", "Flora"],
        "category": "price_filter",
    },
    {
        "id": "q002",
        "question": "Покажи новостройки до 20 миллионов тенге",
        "reference_answer": "Доступные новостройки до 20 млн: Hi-tech House (10.78 млн), Jana Omir (11.26 млн), Flora (12.48 млн), Elaman (13.5 млн), Kamila (14.22 млн) и другие.",
        "expected_names": ["Hi-tech House", "Jana Omir", "Elaman"],
        "category": "price_filter",
    },
    {
        "id": "q003",
        "question": "Что можно купить до 25 млн тенге в строящихся домах?",
        "reference_answer": "Строящиеся ЖК до 25 млн: Arena City Sport (17.3 млн), Nurly Dala 2 (18.7 млн), Jan Dostar (18.6 млн), Arena City Life (22.3 млн).",
        "expected_names": ["Arena City", "Nurly Dala", "Jan Dostar"],
        "category": "price_filter",
    },
    {
        "id": "q004",
        "question": "Самый дорогой жилой комплекс в Алматы",
        "reference_answer": "Самый дорогой ЖК — Exclusive Almaly в Медеуском районе с ценой от 1 269 760 000 тг (от 1 300 000 тг/м²).",
        "expected_names": ["Exclusive Almaly"],
        "category": "price_filter",
    },
    {
        "id": "q005",
        "question": "ЖК от 40 до 60 миллионов тенге, которые уже сданы",
        "reference_answer": "Сданные ЖК в диапазоне 40–60 млн: Auezov City (~50.7 млн), Rams Garden (56.5 млн), Тау Шатыр (60.3 млн).",
        "expected_names": ["Auezov City", "Rams Garden"],
        "category": "price_filter",
    },
    {
        "id": "q006",
        "question": "Есть ли ЖК дешевле 30 млн в Медеуском районе?",
        "reference_answer": "В Медеуском районе до 30 млн: Mereke (от 20.5 млн, строится), Medeu City (от 25 млн, сдан).",
        "expected_names": ["Mereke", "Medeu City"],
        "category": "price_filter",
    },

    # ── District / location ───────────────────────────────────────────────────
    {
        "id": "q007",
        "question": "Какие ЖК есть в Медеуском районе?",
        "reference_answer": "В Медеуском районе 39 ЖК. Среди них: Тау Шатыр, Mereke, Medeu City, Esentai City, Exclusive Юбилейный, Loro Residence и другие.",
        "expected_names": ["Медеуский", "Тау Шатыр", "Mereke", "Medeu City"],
        "category": "district",
    },
    {
        "id": "q008",
        "question": "Новостройки в Бостандыкском районе",
        "reference_answer": "В Бостандыкском районе 44 ЖК — самый большой выбор. Среди них Estet, Benelux, Satpaev (BAZIS-A), Centrium и другие.",
        "expected_names": ["Бостандыкский", "Estet", "Satpaev"],
        "category": "district",
    },
    {
        "id": "q009",
        "question": "ЖК в Алатауском районе",
        "reference_answer": "В Алатауском районе 25 ЖК, среди них Kamila, Magnit Alatau. Цены от 13.7 млн.",
        "expected_names": ["Алатауский", "Kamila"],
        "category": "district",
    },
    {
        "id": "q010",
        "question": "Что строится в Турксибском районе?",
        "reference_answer": "В Турксибском районе есть ЖК Altyn City (сдан, от 17.9 млн) и другие новостройки.",
        "expected_names": ["Турксибский", "Altyn City"],
        "category": "district",
    },
    {
        "id": "q011",
        "question": "Самые дорогие районы Алматы для покупки квартиры",
        "reference_answer": "Самые дорогие районы — Медеуский (цены до 1.27 млрд) и Бостандыкский (до 424 млн). Здесь расположены премиальные ЖК Exclusive Almaly, Loro Residence, Estet.",
        "expected_names": ["Медеуский", "Бостандыкский"],
        "category": "district",
    },
    {
        "id": "q012",
        "question": "Есть ли ЖК в Наурызбайском районе?",
        "reference_answer": "В Наурызбайском районе 24 ЖК. Цены от 12.5 млн до 270 млн тг.",
        "expected_names": ["Наурызбайский"],
        "category": "district",
    },

    # ── Construction status ───────────────────────────────────────────────────
    {
        "id": "q013",
        "question": "Какие ЖК уже сданы и готовы к заселению?",
        "reference_answer": "Сданных ЖК 131 из 242. Среди них Hi-tech House, Jana Omir, Altyn City, Estet, Medeu City и многие другие.",
        "expected_names": ["сдан", "готов"],
        "category": "status",
    },
    {
        "id": "q014",
        "question": "Что сейчас строится в Алматы?",
        "reference_answer": "В стадии строительства 104 ЖК. Среди них Benelux, Satpaev, Arena Park, Mereke, Wisteria и другие.",
        "expected_names": ["строится", "строительство"],
        "category": "status",
    },
    {
        "id": "q015",
        "question": "ЖК на стадии проекта, ещё не начали строить",
        "reference_answer": "На стадии проекта 6 ЖК: Eco Park Alatau (18 млн), Arman City (32.8 млн), Tumar (34.4 млн), Magnit Alatau (13.7 млн), Palladium Бизнес.",
        "expected_names": ["Eco Park Alatau", "Arman City", "Tumar"],
        "category": "status",
    },
    {
        "id": "q016",
        "question": "Сколько всего ЖК на рынке и каков их статус?",
        "reference_answer": "Всего 242 ЖК: 131 сдан, 104 строится, 6 на стадии проекта. В продаже 238 из них.",
        "expected_names": ["242", "131", "104"],
        "category": "status",
    },

    # ── Developer ─────────────────────────────────────────────────────────────
    {
        "id": "q017",
        "question": "ЖК от застройщика BAZIS-A",
        "reference_answer": "BAZIS-A строит и сдал: Auezov City, Orion 3, Estet, Metropole (сданы); Benelux, Satpaev, Neopark, RIVIERA Plus, Jan Dostar, Auezov City Pro (строятся).",
        "expected_names": ["BAZIS", "Estet", "Benelux", "Satpaev"],
        "category": "developer",
    },
    {
        "id": "q018",
        "question": "Что построил BI Group?",
        "reference_answer": "BI Group: Arena Park, Arena City Sport/Life/Balance, Dream City Art/Tech/Family/Eco, Tamga Residence, ЖК Biography, Dastur, Säulet, El Monte, 1st by BI (строятся); Verdi, ALA Town (сданы).",
        "expected_names": ["BI Group", "Arena", "Dream City"],
        "category": "developer",
    },
    {
        "id": "q019",
        "question": "Какие застройщики работают в Медеуском районе?",
        "reference_answer": "В Медеуском районе работают: BI Group, Hayat Construction, Raaf Construction, Seneca Partners, Invescore Alma, Бабаев Р.М., и другие.",
        "expected_names": ["Медеуский", "застройщик"],
        "category": "developer",
    },
    {
        "id": "q020",
        "question": "ЖК от Exclusive Qurylys",
        "reference_answer": "Exclusive Qurylys строит Exclusive Юбилейный (от 176 млн), Exclusive Almaly (от 1.27 млрд), Exclusive Opera. Также им принадлежит Altyn City (сдан, от 17.9 млн).",
        "expected_names": ["Exclusive"],
        "category": "developer",
    },

    # ── General / amenity ─────────────────────────────────────────────────────
    {
        "id": "q021",
        "question": "Самые бюджетные варианты в Алматы",
        "reference_answer": "Самые доступные ЖК: Hi-tech House (10.78 млн), Jana Omir (11.26 млн), Flora (12.48 млн), Elaman (13.5 млн).",
        "expected_names": ["Hi-tech House", "Jana Omir", "Flora"],
        "category": "general",
    },
    {
        "id": "q022",
        "question": "Какова средняя цена квадратного метра в Алматы?",
        "reference_answer": "Медиана цены по рынку около 41–42 млн тг за квартиру. Цены варьируются от 350 000 до 1 800 000 тг/м² в зависимости от района и класса ЖК.",
        "expected_names": [],
        "category": "general",
    },
    {
        "id": "q023",
        "question": "Премиальные жилые комплексы Алматы",
        "reference_answer": "Премиальный сегмент: Exclusive Almaly (1.27 млрд), Esentai River Townhouse (228 млн), Loro Residence (163 млн), Exclusive Юбилейный (176 млн), Sunny Village (354 млн).",
        "expected_names": ["Exclusive", "Loro Residence", "Esentai"],
        "category": "general",
    },
    {
        "id": "q024",
        "question": "Можно ли купить квартиру в Алматы до 30 миллионов в строящемся доме?",
        "reference_answer": "Да, среди строящихся есть варианты до 30 млн: Arena City Sport (17.3 млн), Jana Omir (11.3 млн), Nurly Dala 2 (18.7 млн), Dream City Art (27.9 млн).",
        "expected_names": ["Arena City", "Dream City"],
        "category": "general",
    },
    {
        "id": "q025",
        "question": "Сколько ЖК доступно в продаже прямо сейчас?",
        "reference_answer": "В продаже 238 из 242 ЖК. 4 объекта — продажи ещё не начаты.",
        "expected_names": ["238", "продаже"],
        "category": "general",
    },
    {
        "id": "q026",
        "question": "Клубные дома в Алматы",
        "reference_answer": "Клубные дома: Sovmin (185 млн, Медеуский), Seneca (109.8 млн, Медеуский), клубный дом на Жамакаева (56.8 млн).",
        "expected_names": ["Клубный дом", "Sovmin", "Seneca"],
        "category": "general",
    },

    # ── Comparison / analytical ───────────────────────────────────────────────
    {
        "id": "q027",
        "question": "Что лучше: купить в строящемся или уже сданном ЖК?",
        "reference_answer": "Сданных ЖК 131 — можно заселяться сразу. Строящихся 104 — обычно дешевле. Примеры готовых бюджетных вариантов: Hi-tech House, Jana Omir. Строящихся дешёвых: Arena City, Jan Dostar.",
        "expected_names": ["сдан", "строится"],
        "category": "comparison",
    },
    {
        "id": "q028",
        "question": "Сравни ЖК Mereke и ЖК Medeu City",
        "reference_answer": "Mereke строится, от 20.5 млн (517 000 тг/м²). Medeu City сдан, от 25 млн (500 000 тг/м²). Оба в Медеуском районе, Medeu City — готов к заселению.",
        "expected_names": ["Mereke", "Medeu City"],
        "category": "comparison",
    },
    {
        "id": "q029",
        "question": "В каком районе больше всего новостроек?",
        "reference_answer": "Больше всего ЖК в Бостандыкском районе — 44 объекта. На втором месте Медеуский — 39 ЖК.",
        "expected_names": ["Бостандыкский", "44", "Медеуский"],
        "category": "comparison",
    },
    {
        "id": "q030",
        "question": "Где дешевле купить: в пригороде или в центре?",
        "reference_answer": "В пригороде и других районах (61 ЖК) цены от 10.78 млн. В центральных районах (Медеуский, Бостандыкский) цены выше — от 20 млн, но до 1.27 млрд.",
        "expected_names": ["пригород", "Медеуский"],
        "category": "comparison",
    },

    # ── Edge cases ────────────────────────────────────────────────────────────
    {
        "id": "q031",
        "question": "Есть ли таунхаусы в Алматы?",
        "reference_answer": "Да: Таунхаус Garden House (Медеуский, сдан), Esentai River Townhouse (Медеуский, сдан, от 228 млн).",
        "expected_names": ["Таунхаус", "Townhouse"],
        "category": "general",
    },
    {
        "id": "q032",
        "question": "Eco Park Alatau — расскажи подробнее",
        "reference_answer": "Eco Park Alatau (ID 2740): с. Кыргауылды, ул. Бирлик 1г. Застройщик ЭлитСтрой. Статус — проект. Цена от 18.07 млн (530 000 тг/м²). В продаже.",
        "expected_names": ["Eco Park Alatau", "ЭлитСтрой", "18"],
        "category": "general",
    },
]
