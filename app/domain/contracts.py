PROFILE = {"title": "环芦器务·气动工具授权送修", "summary": "环芦器务的 8 人售后组接到轻型气动工具漏气或间歇类报修。转单员原本按品牌查授权商，往往漏掉有适合故障族资质的跨品牌站点，也会把已满台架的站点交给送修员。",
           "direction": "故障词多路召回、认证和维修能力日历", "object": "轻型气动工具售后症状、维修站授权和台架交班容量",
           "outcome": "附故障族授权与确认可接件工作日的售后送修交接票",
           "workflow": ["08:00 录入维修伙伴当日台架可接分钟。", "08:30 用 hiss at inlet 查询 Fawn 品牌轻型工具。",
                        "08:40 比对品牌授权、故障族授权和替代词。", "09:00 按当前查询候选派出 GA-405。",
                        "09:20 收到东渠站台架收紧，更新经确认的维修分钟。", "09:30 验证派修候选和等待原因。"]}
BASE = {"kind": "partner", "title": "Inlet maintenance desk", "active": True, "revision": 1, "certificate_until": 80,
        "families": ["inlet-leak"], "brands": ["fawn"], "region": "east", "models": ["FW-11"], "start_day": 43,
        "calendar": {"43": 120, "44": 80}, "priority": 2}
RECORDS = [
    {**BASE, "id": "SV-21", "title": "East canal inlet desk"},
    {**BASE, "id": "SV-23", "title": "North inlet desk", "region": "north", "brands": [], "models": [], "priority": 1},
    {**BASE, "id": "SV-25", "title": "Motor bench", "families": ["work-cycle"], "certificate_until": 90,
     "models": [], "revision": 2},
    {**BASE, "id": "SV-28", "title": "Closed inlet desk", "certificate_until": 43},
    {"id": "GA-404", "kind": "job", "partner": "SV-21", "state": "reserved", "day": 43, "minutes": 45},
]
POLICY = {"day": 43, "regions": ["east", "north"], "route_limit": 10, "aliases": {
    "inlet-leak": ["hiss at inlet", "air leak", "inlet"], "work-cycle": ["intermittent", "stalls", "sticking"]},
    "minimum_bench": {"inlet-leak": 40, "work-cycle": 70}}
OTHER_POLICY = {**POLICY, "route_limit": 12}
MAIN = {"text": "hiss at inlet", "brand": "fawn", "model": "FW-11", "region": "east", "before": 43}
DEMOS = [(MAIN, "SV-21"), ({**MAIN, "brand": "other", "model": "ZZ-11"}, "SV-23"),
         ({**MAIN, "text": "intermittent"}, "SV-25"), ({**MAIN, "text": "air leak intermittent"}, None),
         ({**MAIN, "text": "unknown symptom"}, None)]
COMMANDS = {"reserve_repair": "重新核验授权路线和容量，登记送修单。",
            "revise_partner_calendar": "用维修站当班回执更新日历，保留已登记工单。"}
PUBLISHER_COMMANDS = {"revise_partner_calendar"}
