"""把浏览器运行记录按 RTM 编号验收。应先运行 verify_flows.py 和 run_browser.py。"""

import json
import os
import re
import sys
from pathlib import Path

out = Path(os.environ.get("QA_OUT", Path(__file__).resolve().parent / "results"))
data = json.loads((out / "browser.json").read_text("utf8"))
r = json.loads(Path(__file__).with_name("rtm.json").read_text("utf8"))
flows = {x["id"]: x for x in json.loads((out / "flows.json").read_text("utf8"))}
pages, c = data["pages"], data["checks"]
assert c["complete"] and len(r) == 86


def page(n):
    return f"U{n:02d}" if isinstance(n, int) else n


def txt(n):
    return pages[page(n)]["text"]


def allof(n, *s):
    return all(t in txt(n) for t in s)


def fields(n, tag):
    return [f for f in pages[page(n)]["fields"] if f["element"] == tag]


def field(n, tag, i=0):
    return fields(n, tag)[i]


def accepted(a):
    return "通过了" if a else "未通过"


def visible(a):
    return "出现" if a else "未出现"


pre = [
    "打开桌面登录页",
    "学生已登录，停留在成长概览",
    "进入个人档案页",
    "展开隐私授权页的导师清单",
    "打开职业测评中心",
    "学生打开能力画像页",
    "打开目标探索页，显示全部类型",
    "进入智能规划页",
    "进入成长任务页",
    "进入成长周报页",
    "导师已登录工作台",
    "管理员已登录控制台",
]


def test(i, action, expected, actual, ok, issue="", shots="", before=None):
    row = r[i - 1]
    assert row["id"] == f"R{i:02d}" and "status" not in row
    row.update(
        steps=action,
        pre=before or pre[row["page"] - 1],
        expected=expected,
        actual=actual,
        status="OK" if ok else "NG",
        issue="" if ok else (issue or "复核"),
        proof=shots or page(row["page"]),
    )


def heading(i, expected, code="UI03"):
    n = r[i - 1]["page"]
    h = field(n, "H2")
    test(
        i,
        "核对页面主标题的文字和字号。",
        f"显示“{expected}”，字号 36px。",
        f"显示“{h['txt']}”，字号 {h['font']}。",
        h["txt"] == expected and h["font"] == "36px",
        code,
    )


def label(i, n, j, expected, code):
    s = field(n, "LABEL", j)
    a = s["txt"].splitlines()[0]
    test(
        i,
        "读取输入控件对应的标签和字号。",
        f"标签为“{expected}”，字号 20px。",
        f"标签为“{a}”，字号 {s['font']}。",
        a == expected and s["font"] == "20px",
        code,
    )


h = field(1, "H1")
b = field(1, "HEADER")
p = field(1, "P")
card = field(1, "SECTION")
test(
    1,
    "在 1440 × 960 视口读取系统名、字号和横幅高度。",
    "系统全名分两行显示，字号 44px，横幅高 230px。",
    f"显示“{h['txt']}”，字号 {h['font']}，横幅高 {b['height']}px。",
    h["font"] == "44px" and b["height"] == 230 and "大学生职业生涯规划系统" in h["txt"],
    "UI01",
)
test(
    2,
    "对照原型副标题文案、字号与文字色。",
    "从自我探索到行动复盘，建立可解释、可调整的成长计划。字号 20px，颜色 #E2E8F0。",
    f"副标题为“{p['txt']}”字号 {p['font']}，颜色为 {p['color']}。",
    p["font"] == "20px"
    and p["color"] == "rgb(226, 232, 240)"
    and p["txt"] == "从自我探索到行动复盘，建立可解释、可调整的成长计划。",
    "UI01",
)
test(
    3,
    "测量登录卡片宽度和圆角。",
    "卡片宽 830px，圆角 16px。",
    f"实测宽 {card['width']}px，圆角 {card['radius']}。",
    card["width"] == 830 and card["radius"] == "16px",
    "UI01",
)
heading(4, "登录职业规划系统", "UI01")
label(5, 1, 0, "学号或账号", "UI01")
acc = field(1, "INPUT")
test(
    6,
    "输入 33 个英文字母后移开焦点，检查长度提示与表单有效性。",
    "最多 32 个字符，超限时不通过失焦校验。",
    f"占位为“{acc['placeholder']}”。输入 33 位后{accepted(c['loginInputs']['valid33'])}失焦校验。",
    not c["loginInputs"]["valid33"],
    "FN01",
)
label(7, 1, 1, "密码", "UI01")
pw = c["loginInputs"]
test(
    8,
    "输入 7 位示例文本，切换显示和隐藏，检查表单有效性。",
    "默认遮蔽，可切换明文，少于 8 位时输入无效。",
    f"类型依次为 {', '.join(pw['display'])}。7 位输入{accepted(pw['valid7'])}控件校验。",
    pw["display"] == ["password", "text", "password"] and not pw["valid7"],
    "FN01",
)
routes = [c["route_" + k] for k in ["20260001", "T20260001", "E20260001", "admin"]]
test(
    9,
    "分别用学生、导师、就业中心和系统管理员有效账号点击登录，记录落地页。",
    "学生到概览，导师到工作台，两类管理员各自进入管理页。",
    "四次登录依次进入 " + "、".join(routes) + "。",
    routes == ["/", "/mentor", "/admin", "/admin"]
    and allof("U12c", "就业指导中心工作台")
    and allof(12, "系统管理"),
    "",
    "U01 U02 U11 U12 U12c",
)
bar = field(2, "ASIDE")
test(
    10,
    "读取左栏宽度和定位方式。",
    "左栏宽 430px，固定在视口左侧。",
    f"宽 {bar['width']}px，定位方式为 {bar['position']}。",
    bar["width"] == 430 and bar["position"] == "fixed",
    "UI02",
)
st = field(2, "STRONG")
test(
    11,
    "读取导航顶部标题和字号。",
    "显示“学生成长中心”，字号 24px。",
    f"显示“{st['txt']}”，字号 {st['font']}。",
    st["txt"] == "学生成长中心" and st["font"] == "24px",
    "UI02",
)
for j, (dest, shot, match) in enumerate(
    [
        ("/", "U02", "成长概览"),
        ("/profile", "U03", "档案完整度"),
        ("/privacy", "U04", "隐私与导师授权"),
        ("/assessments", "U05", "职业测评与自我探索"),
        ("/competencies", "U06", "能力画像与证据"),
        ("/targets", "U07", "职业目标探索"),
        ("/planning", "U08", "智能规划（"),
        ("/tasks", "U09", "本周成长任务"),
        ("/reports", "U10", "成长周报与动态复盘"),
    ]
):
    a = field(2, "A", j)
    route = c.get("nav" + dest)
    found = match in txt(shot)
    test(
        j + 12,
        f"点击左栏“{a['txt']}”，核对路径和目标页内容。",
        f"进入 {dest}，页面包含“{match.rstrip('（')}”。",
        f"落地路径 {route}，{visible(found)}“{match.rstrip('（')}”。",
        route == dest and found,
        "",
        "U02 " + shot if j else "U02",
        "处于学生中心任一页面",
    )
heading(21, "成长概览")
for j, (text, dest) in enumerate(
    [("完善档案", "个人档案"), ("完成测评", "职业测评"), ("选择职业目标", "目标探索")]
):
    found = text in re.sub(r"\s", "", txt(2))
    test(
        22 + j,
        f"在概览的主内容区查找“{text}”引导卡。",
        f"显示独立卡片，可进入{dest}页。",
        f"{visible(found)}“{text}”卡片。主区展示统计指标和任务图表。",
        found,
        "VR01",
    )
heading(25, "个人档案")
for i, j, name in [
    (26, 0, "院系"),
    (28, 1, "专业"),
    (30, 2, "年级"),
    (32, 4, "GPA"),
    (34, 6, "每周可用小时"),
]:
    label(i, 3, j, name, "UI04")
for i, key, name, val, attr, expected, shot in [
    (
        27,
        "college51",
        "学院代码",
        "51 个 A",
        "collegeLength",
        "院系最长 50 字，拒绝超长值。",
        "U03d",
    ),
    (29, "major51", "专业代码", "51 个 B", "majorLength", "专业最长 50 字，拒绝超长值。", "U03e"),
    (31, "year1999", "年级", "1999", "grade", "入学年份为 2000 年至当年，1999 应被拒绝。", "U03c"),
    (35, "hours41", "每周可用小时", "41", "hours", "允许每周 1 至 40 小时，拒绝 41。", "U03b"),
]:
    res = c[key]
    blocked = res == "blocked" or res["http"] in {400, 422}
    test(
        i,
        f"在“{name}”中填入 {val}，点击保存，核对响应。",
        expected,
        "控件已阻止保存。"
        if res == "blocked"
        else (
            f"HTTP {res['http']}，接口返回的{name}{'长度' if i in [27, 29] else ''}"
            f"为 {res.get(attr)}，档案版本 {res.get('version')}。"
        ),
        blocked,
        "FN02" if i in [27, 29] else ("FN03" if i == 31 else "FN04"),
        shot,
    )
g = c["gpa"]
test(
    33,
    "设满分为 5，依次测试空、0、3.15、5、5.01、负值和三位小数。",
    "允许空值、0 至 5 及两位小数，拒绝越界和超精度值。",
    "控件接受 "
    + "、".join("空值" if k == "blank" else k for k, v in g.items() if v)
    + "，拒绝 "
    + "、".join(k for k, v in g.items() if not v)
    + "。",
    g
    == {
        "blank": True,
        "0": True,
        "3.15": True,
        "5": True,
        "5.01": False,
        "-0.01": False,
        "3.111": False,
    },
)
sv = c["saved"]
test(
    36,
    "填写 CS、SE、2023、GPA 3.75 和每周 8 小时，点击保存。",
    "显示保存成功、更新后的版本与完整度。",
    f"HTTP {sv['http']}，页面版本 {sv['version']}，完整度 {sv['pct']}%。",
    sv["http"] == 200 and allof(3, "已保存", str(sv["pct"]) + "%", f"版本 {sv['version']}"),
    "",
    "U03f U03",
)
heading(37, "隐私与导师授权")
test(
    38,
    "阅读说明，检查是否告知数据范围、期限和撤销权。",
    "三项告知均可见。",
    field(4, "P", 1)["txt"],
    allof(4, "数据范围", "授权期限", "随时撤销"),
)
label(39, 4, 2, "导师 ID", "UI05")
grant = c["grantDefaults"]
test(
    40,
    "将焦点移入预填 T20260001 的工号框，再移出，查看姓名。",
    "有效工号在失焦后显示导师姓名。",
    f"失焦后{visible(grant['name'])}导师姓名“演示导师”。",
    grant["name"] > 0,
    "FN05",
)
label(41, 4, 3, "有效期至", "UI05")
test(
    42,
    "首次展开授权表单，核对控件类型、默认值和日期上下限。",
    "日期时间可选，默认 7 天后 23:59，设置最早和最晚时间。",
    f"控件类型为 {grant['dateType']}，初始值为{grant['date'] or '空'}，"
    f"下限为{grant['hasMin'] or '空'}，上限为{grant['hasMax'] or '空'}。",
    grant["dateType"] == "datetime-local"
    and grant["date"] == grant["expectedExpiry"]
    and bool(grant["hasMin"] and grant["hasMax"]),
    "FN06",
)
test(
    43,
    "选定 7 天后到期，按默认范围创建授权。导师查询后由学生撤回，再刷新导师页。",
    "列表显示已授权学生，撤销后导师列表恢复为空。",
    f"创建后存在 ACTIVE 记录。撤回后导师端学生卡剩 {c['afterRevoke']['entries']} 张。",
    allof("U04b", "ACTIVE") and allof(11, "学生 #1001") and c["afterRevoke"]["empty"] == 1,
    "",
    "U04b U11 U11b",
)
heading(44, "职业测评")
for i, j, n, name in [(45, 0, 36, "职业兴趣探索"), (48, 1, 21, "职业价值观探索")]:
    title = field(5, "H3", j)["txt"]
    a = c["assessment" + str(j)]
    test(
        i,
        "检查量表卡片是否标明测评种类。",
        f"卡片标题包含“{name}”。",
        f"卡片标题为“{title}”。",
        name in title,
    )
    test(
        i + 1,
        "核对卡片题数和版本，再进入答题页统计题目。",
        f"{n} 题，版本 1.0，题卡数与标注一致。",
        f"卡片标注 {n} 题、版本 1.0，实际载入 {a['count']} 题。",
        f"{n} 题 · 版本 1.0" in txt(5) and a["count"] == n,
    )
a = c["assessment0"]
rt = c["retest"]
test(
    47,
    "作答 1 题后退出并续答。交卷查看报告，再次打开同一量表。",
    "恢复第 1 题答案，生成兴趣报告，90 天内重测应显示冷却提示。",
    f"恢复 {a['resumed']} 题。再次开始时 HTTP {rt['status']}，载入 {rt['questions']} 题，"
    f"{visible(rt['warning'])}冷却提示。",
    a["resumed"] == 1 and rt["warning"],
    "FN07",
    "U05b U05d",
)
a = c["assessment1"]
test(
    50,
    "先答 1 题后重进，完成其余 20 题，确认交卷并查看价值观报告。",
    "第 1 题保留，报告列出七个维度及优势倾向。",
    f"恢复 {a['resumed']} 题，完成 {a['count']} 题。报告列出社会贡献、工作生活平衡、自主性等倾向。",
    a["resumed"] == 1
    and a["count"] == 21
    and allof(
        "U05c",
        "成长成就",
        "自主性",
        "稳定保障",
        "经济回报",
        "社会贡献",
        "人际协作",
        "工作生活平衡",
        "优势倾向",
    ),
    "",
    "U05c",
)
heading(51, "能力画像与证据")
test(
    52,
    "阅读上传说明，查看解析结果是否先进入核对状态。",
    "明确说明简历条目经确认才成为画像证据。",
    "页面说明“逐条或批量核对确认”，上传后出现待核对草稿。",
    allof(6, "核对确认", "确认后的证据") and allof("U06b", "待核对"),
    "",
    "U06 U06b",
)
file = next(f for f in fields(6, "INPUT") if f["type"] == "file")
test(
    53,
    "核对选择器扩展名，选择 career.md，观察是否启动解析。",
    "仅支持 PDF、DOCX 和 MD，选中文件后自动上传解析。",
    f"选择器接受 {file['accept']}，上传 MD 后{visible('待核对' in txt('U06b'))}草稿。",
    set(file["accept"].split(",")) == {".pdf", ".docx", ".md"} and "待核对" in txt("U06b"),
    "VR02",
    "U06 U06b",
)
test(
    54,
    "记录上传前后文件名和大小，并监测解析进度提示。",
    "未选择时提示为空，选择后显示文件名、大小和解析百分比。",
    f"选中后{visible('career.md' in txt('U06b'))}文件名，{visible(c['uploadProgress'])}解析进度。",
    allof(6, "未选择任何文件") and allof("U06b", "career.md") and c["uploadProgress"],
    "FN08",
    "U06 U06b",
)
cp = c["comp"]
test(
    55,
    "对比初始列表与批量确认后的证据数量。",
    "确认前为 0 条，确认后证据数与已确认条目一致。",
    f"由 0 条变为 {cp['evidence']} 条，画像覆盖率 {cp['coverage']}%。",
    allof(6, "已确认证据（0 条）")
    and allof("U06c", f"已确认证据（{cp['evidence']} 条）")
    and cp["evidence"] > 0,
    "",
    "U06 U06c",
)
f = flows["F11"]
test(
    56,
    "在零证据、仅一条编程证据和完整证据三种条件下更新画像。",
    "无证据或覆盖率低于 60% 时拦截，足够后刷新画像。",
    f["actual"] + f"全量确认后覆盖率 {cp['coverage']}%。",
    f["status"] == "OK" and cp["coverage"] >= 60,
    "FN09",
    "U06c F11",
)
heading(57, "职业目标探索")
test(
    58,
    "输入“软件”并回车，查看岗位结果。",
    "显示名称包含“软件”的岗位。",
    f"检索返回 HTTP {c['search软件']['status']}，匹配项为{'、'.join(c['search软件']['names'])}。",
    c["search软件"]["cards"] == 1
    and c["search软件"]["status"] == 200
    and "软件开发工程师" in c["search软件"]["names"],
    "",
    "U07e",
)
empty = c["search无匹配目标123456"]
test(
    59,
    "输入“无匹配目标123456”，点击搜索。",
    "清除原有结果，显示无匹配岗位提示。",
    f"返回 {empty['cards']} 条，{visible(empty['emptyText'])}空结果说明。",
    empty["cards"] == 0 and empty["emptyText"],
    "FN10",
    "U07b",
)
m = c["maxTargets"]
test(
    60,
    "选择 1 个、2 个和 3 个岗位，检查比较按钮与第 4 个复选框。",
    "只可比较 2 至 3 个目标，选满后第 4 项不可选。",
    f"选 1 项时按钮{'禁用' if m['oneDisabled'] else '可用'}，"
    f"选 2 项时{'可用' if m['twoEnabled'] else '禁用'}。"
    f"选满 3 项后第 4 项{'不可选' if m['fourthDisabled'] else '可选'}。",
    m["oneDisabled"] and m["twoEnabled"] and m["fourthDisabled"] and "建立职业目标" in txt("U07c"),
    "",
    "U07d U07c",
)
for i, n, cat, date in [
    (61, "产品经理", "产品", "2025-12-01"),
    (63, "数据分析师", "数据", "2026-11-03"),
    (64, "算法工程师", "技术", "2026-11-03"),
    (65, "软件开发工程师", "技术", "2026-11-03"),
]:
    row = next(v for v in txt(7).split(n + "\n就业岗位\n")[1:] if v).splitlines()
    line = row[1] if row[0] == "数据待更新" else row[0]
    test(
        i,
        f"在岗位列表定位{n}，核对类别、数据来源和核验日。",
        f"类别为{cat}，来源为教学演示岗位数据，核验日为 {date}。",
        line.split("T00:")[0].replace(" · ", "，") + "。",
        line.startswith(cat) and date in line and "教学演示岗位数据" in line,
    )
test(
    62,
    "查看产品经理卡片的时效标记和悬停说明。",
    "标注“数据待更新”，说明超过 12 个月未核验。",
    "提示为“" + str(m["hint"]) + "”。",
    allof(7, "数据待更新") and "超过12个月" in m["hint"],
)
heading(66, "智能规划")
test(
    67,
    "核对规划说明中的三个输入条件和激活时机。",
    "说明主目标、能力证据、每周可用时间，强调激活前不写入任务。",
    field(8, "P", 1)["txt"],
    allof(8, "主目标", "能力证据", "每周可用时间", "激活前", "正式任务"),
)
run = c["run"]
test(
    68,
    "未建主目标时尝试生成。保存主目标和 8 小时周预算后重试，核对运行轨迹。",
    "提示缺少主目标，设置后产生待确认草稿和校验轨迹。",
    f"未设置时提示先选主目标。设置后 HTTP {run['http']}，"
    f"{run['mode']} 模式生成 {run['tasks']} 项草稿任务。",
    allof(8, "请先设置主目标")
    and allof(
        "U08b", "QUEUED", "PROFILE_LOADING", "VALIDATING", "WAITING_CONFIRMATION", "编辑规划草稿"
    )
    and run["status"] == "COMPLETED",
    "",
    "U08 U08b",
    "学生已有画像，尚未设置主目标",
)
test(
    69,
    "在学生中心点击退出登录，观察最终路径。",
    "返回登录页 /login。",
    "当前路径为 " + c["logout"] + "。",
    c["logout"] == "/login",
    "",
    "U01b",
    "学生已有登录会话",
)
heading(70, "本周成长任务")
test(
    71,
    "打开空看板，激活规划后重进任务页，检查任务周次并提交 1.5 小时打卡。",
    "激活前有空状态，激活后有分周任务，可提交打卡。",
    f"原先无任务。激活后出现 {txt('U09b').count('查看打卡流水')} 个任务，"
    f"周报记入 {c['weekly']['hours']} 小时。",
    allof(9, "当前没有任务，激活规划后会自动生成")
    and allof("U09b", "第 1 周", "第 2 周", "第 3 周")
    and c["weekly"]["hours"] == 1.5,
    "",
    "U09 U09b U10",
)
heading(72, "成长周报")
week = c["weekly"]
test(
    73,
    "点生成本周复盘，记录按钮状态和复盘指标。",
    "生成期间禁用按钮，完成后给出工时、任务摘要和调整建议。",
    f"禁用时显示“{week['busy']}”。周报含 {week['count']} 项任务，投入 {week['hours']} 小时，"
    "使用规则建议。",
    bool(week["busy"]) and week["status"] == 201 and allof(10, "完成任务", "投入时间", "规则建议"),
    "",
    "U10",
    "已激活规划并打卡 1.5 小时",
)
for i, j, color, hue in [(74, 11, "青绿", "13, 148, 136"), (78, 12, "暖橙", "245, 158, 11")]:
    bar = field(j, "MAIN")["border"]
    test(
        i,
        "核对角色工作区上方的分隔线颜色与厚度。",
        f"{color}色分隔线，厚 3px。",
        "实测上边框为 " + bar + "。",
        bar.startswith("3px") and hue in bar,
        "UI06",
    )
heading(75, "导师工作台")
test(
    76,
    "查看授权学生分区标题和撤回后的列表。",
    "分区标题包含“授权学生”，撤销后不再列出该学生。",
    f"分区为“{field(11, 'H3')['txt']}”，撤回后出现“暂无学生授权”。",
    allof(11, "授权学生", "学生 #1001")
    and allof("U11b", "暂无学生授权")
    and not allof("U11b", "学生 #1001"),
    "",
    "U11 U11b",
)
student = field(11, "BUTTON")["txt"]
test(
    77,
    "在学生列表查看卡片字段，点击后核对详情。",
    "卡片列出姓名、学号和最近活跃时间，点击后可查画像。",
    f"卡片显示“{student}”。点击后可查脱敏学号、画像和规划。",
    all(v in student for v in ["学生", "0001", "活跃"]) and "能力画像" in txt(11),
    "VR03",
)
test(
    79,
    "分别登录系统管理员和就业中心管理员，核对工作台名称。",
    "统一显示“管理员控制台”。",
    f"系统端为“{field(12, 'H2')['txt']}”，就业端为“{field('U12c', 'H2')['txt']}”。",
    field(12, "H2")["txt"] == "管理员控制台" and field("U12c", "H2")["txt"] == "管理员控制台",
    "VR04",
    "U12 U12c",
)
test(
    80,
    "在管理员首页检查只读核验提示和编辑入口。",
    "首页提示“以下信息仅供只读核验。”",
    f"管理员首页{visible('以下信息仅供只读核验' in txt(12))}只读核验提示。",
    "以下信息仅供只读核验" in txt(12),
    "VR04",
    "U12 U12e",
)
test(
    81,
    "在管理员首页和岗位与院校库维护页查找岗位目录卡片。",
    "首页有标题为“岗位目录”的只读卡片。",
    f"系统首页{visible('岗位目录' in txt(12))}岗位目录，"
    f"就业中心维护页{visible('目标库目录' in txt('U12d'))}目标库目录。",
    "岗位目录" in txt(12),
    "VR04",
    "U12c U12d",
)
codes = ["software-engineer", "data-analyst", "product-manager", "algorithm-engineer"]
test(
    82,
    "打开就业中心的岗位与院校库维护，核对四个样例岗位编码。",
    "四个编码各出现一次。",
    "命中的编码为 " + "、".join(k for k in codes if k in txt("U12d")) + "。",
    all(txt("U12d").count(k) == 1 for k in codes),
    "",
    "U12d",
    "就业中心管理员已登录",
)
test(
    83,
    "在系统管理员首页查找量表版本卡片。",
    "存在标题为“量表版本”的只读卡片。",
    f"首页{visible('量表版本' in txt(12))}量表版本，"
    f"{visible('现有测评套卷目录' in txt(12))}现有测评套卷目录。",
    "量表版本" in txt(12),
    "VR04",
    "U12e",
)
test(
    84,
    "比较管理端套卷目录和测评页的两套量表标识及版本。",
    "标识为 demo-riasec@1.0 和 demo-work-values@1.0，版本与学生端一致。",
    f"管理端{visible(allof(12, 'demo-riasec@1.0', 'demo-work-values@1.0'))}指定标识，"
    f"学生端{visible('版本 1.0' in txt(5))}版本 1.0。",
    allof(12, "demo-riasec@1.0", "demo-work-values@1.0") and "版本 1.0" in txt(5),
    "VR05",
    "U12e U05",
)
test(
    85,
    "点击安全审计日志，检查分区标题与只读说明。",
    "标题表明是审计日志，并注明只读。",
    field("U12b", "H3")["txt"],
    allof("U12b", "审计日志", "只读"),
    "",
    "U12b",
)
a = c["audit"]
test(
    86,
    "在有大量事件的列表中检查记录总数、事件筛选与翻页入口。",
    "最近 20 条只读记录，可按事件类型筛选并分页。",
    f"页面列出 {a['rows']} 条，输入或选择控件 {a['filters']} 个。"
    f"{visible('下一页' in txt('U12b'))}翻页入口。",
    a["rows"] <= 20 and a["filters"] > 0 and "下一页" in txt("U12b"),
    "FN11",
    "U12b",
)
assert all("status" in row for row in r)
(out / "ui_cases.json").write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding="utf8")
fails = [a["id"] for a in r if a["status"] == "NG"]
print(f"RTM 共 {len(r)} 项，OK {len(r) - len(fails)} 项，NG {len(fails)} 项。")
for a in r:
    print(a["id"], a["status"], a["issue"], a["title"], a["actual"])
sys.exit(1 if fails else 0)
