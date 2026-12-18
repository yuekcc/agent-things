#!/usr/bin/env python3
"""中文文本「不说人话」检查器。

在生成或修改文档及代码注释后运行，检查五类问题：
① 生造词/禁用词（`banned_terms.tsv`，大小写不敏感，重叠词按最长命中去重，分 `block`/`warn` 两级）
② 禁用与受限句式（`banned_patterns.txt`，逐条正则匹配，支持 `block`/`warn` 两级）
③ 超长句（段落内按句末标点切分，支持跨行长句，汉字数超过阈值默认 60）
④ 中英混杂（与中文字符相邻且不在 `en_whitelist.txt` 白名单的英文词，自动跳过数值单位与版本号）
⑤ 句法信号（弱动词名词化搭配、单分句连续 4 个及以上「的」、单篇多次使用否定对比句式）

支持自动过滤非检查内容：
- Markdown：跳过顶部 YAML `frontmatter`、`fenced code block`、行内代码、链接目标路径、URL、`HTML` 注释
- 源码文件（`.py`/`.ts`/`.js`/`.go`/`.rs`/`.c`/`.cpp`/`.java`/`.sh` 等）：仅提取注释与 Python `docstring` 检查，保留原行号
- 忽略标记：支持 `shuorenhua-ignore-start` / `shuorenhua-ignore-end`、`shuorenhua-ignore-line`、`shuorenhua-ignore-next-line`

用法示例：
    python3 check_text.py a.md src/app.py  # 检查 Markdown 与源码注释
    python3 check_text.py --stdin < a.md   # 检查标准输入，路径显示为 <stdin>
    python3 check_text.py --self-test      # 运行内置自检与词表同步校验

退出码：有 BLOCK 命中为 1，否则为 0；--exit-zero 强制为 0。
"""
import argparse
import ast
import io
import re
import sys
import tokenize
from pathlib import Path

# 五类检查的类别名（用于输出与统计）
CAT_TERM = "生造词"
CAT_PAT = "禁用句式"
CAT_SYN = "句法"
CAT_LONG = "长句"
CAT_MIX = "中英混杂"
ALL_CATS = (CAT_TERM, CAT_PAT, CAT_SYN, CAT_LONG, CAT_MIX)

FENCE_OPEN_RE = re.compile(r"^\s*(`{3,}|~{3,})")
INLINE_CODE_RE = re.compile(r"(`+)(?:[^`\n]|(?!\1)`)*\1")
MD_LINK_RE = re.compile(r"!?\[([^\]]*)\](\([^)\n]*\))")
MD_REF_DEF_RE = re.compile(r"^(\s*\[[^\]]+\]:)(\s*\S+.*)$")
HTML_COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")
URL_RE = re.compile(r"https?://[^\s>)\]]+")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_.+\-]*")
SENT_SPLIT_RE = re.compile(r"[。！？；]")
CLAUSE_SPLIT_RE = re.compile(r"[，、。！？；：]")
CJK_IDEO_RE = re.compile(r"[\u4e00-\u9fff]")
CJK_ADJ_RE = re.compile(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]")

# 忽略控制标记（在 `HTML` 注释或代码注释中均可生效）
IGNORE_START_RE = re.compile(r"shuorenhua-ignore-start")
IGNORE_END_RE = re.compile(r"shuorenhua-ignore-end")
IGNORE_LINE_RE = re.compile(r"shuorenhua-ignore-line")
IGNORE_NEXT_RE = re.compile(r"shuorenhua-ignore-next-line")

# 段落与列表项边界（标题、列表项起始、圆圈序号、表格行、引用、分割线）
MD_BLOCK_START_RE = re.compile(
    r"^\s*(?:#{1,6}\s|(?:[-*+]|\d+[.)])\s|[①-⑳]|\||>|(?:[-*_]\s*){3,}$)"
)
COMMENT_LIST_START_RE = re.compile(r"^\s*(?:(?:[-*+]|\d+[.)])\s|[①-⑳])")

# 紧跟数字的常见技术单位与标准版本号（免报中英混杂）
NUM_UNIT_RE = re.compile(
    r"(?<![A-Za-z0-9_])\d+(?:\.\d+)?"
    r"(?:ns|us|ms|s|sec|min|h|hr|d|hz|khz|mhz|ghz|"
    r"b|bit|bits|byte|bytes|kb|mb|gb|tb|pb|kib|mib|gib|tib|"
    r"kbps|mbps|gbps|qps|tps|rps|fps|ops|px|pt|em|rem|vw|vh|vmin|vmax|dpi|db|ma|kv|mw|gw)"
    r"(?![A-Za-z0-9_])",
    re.IGNORECASE,
)
SEMVER_RE = re.compile(r"\bv\d+(?:\.\d+)+(?:-[A-Za-z0-9.]+)?\b", re.IGNORECASE)

# 句法信号正则
WEAK_VERB_RE = re.compile(
    r"(?:进行|开展|作出|做出|予以)(?:了|过)?[\u4e00-\u9fff]{0,6}的?"
    r"(处理|操作|分析|修改|优化|校验|初始化|转换|拆分|封装|检查|验证|配置|调整|重构|排查|测试|部署|清理|更新|判断|评估|统计|计算|同步|升级|迁移)"
)
NEG_CONTRAST_RE = re.compile(
    r"(?:(?:不是|并非)[^。！？；\n]{1,30}而是|(?<![不非])是[^，。！？；\n]{1,25}，(?:而不是|而非)[^。！？；\n]{1,25})"
)

# 源码扩展名分类
PYTHON_EXTS = {".py", ".pyw"}
HASH_COMMENT_EXTS = {
    ".sh", ".bash", ".zsh", ".rb", ".pl", ".yaml", ".yml",
    ".toml", ".conf", ".ini", ".mk", ".cmake", ".r",
}
HASH_COMMENT_NAMES = {"makefile", "dockerfile", "containerfile"}
SLASH_COMMENT_EXTS = {
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".hh",
    ".java", ".go", ".rs", ".swift", ".kt", ".kts",
    ".cs", ".php", ".scala", ".dart", ".proto",
    ".css", ".scss", ".less", ".jsonc",
}


def _blank(match):
    """把命中片段替换为等长空格，保持行号与列位置不变。"""
    return " " * (match.end() - match.start())


def _blank_link_target(match):
    """保留 Markdown 链接的显示文本，仅将括号内的目标路径替换为空格。"""
    full = match.group(0)
    target = match.group(2)
    prefix_len = len(full) - len(target)
    prefix = full[:prefix_len]
    if prefix.startswith("!"):
        prefix = " " + prefix[1:]
    return prefix.replace("[", " ").replace("]", " ") + (" " * len(target))


def _blank_ref_def(match):
    """将引用式链接定义的 URL 部分替换为空格。"""
    return " " * len(match.group(1)) + " " * len(match.group(2))


def detect_mode(path_str, explicit_mode="auto"):
    """根据文件路径与显式参数确定预处理模式。"""
    if explicit_mode != "auto":
        return explicit_mode
    if path_str == "<stdin>":
        return "markdown"
    p = Path(path_str)
    ext = p.suffix.lower()
    if ext in PYTHON_EXTS:
        return "python"
    if ext in HASH_COMMENT_EXTS or p.name.lower() in HASH_COMMENT_NAMES:
        return "hash"
    if ext in SLASH_COMMENT_EXTS:
        return "slash"
    return "markdown"


def _apply_ignore_directives(raw_lines):
    """扫描原始行中的 `shuorenhua-ignore` 标记，返回需要整行跳过的行索引集合。"""
    ignored = set()
    in_ignore = False
    skip_next = False
    for idx, line in enumerate(raw_lines):
        if IGNORE_START_RE.search(line):
            in_ignore = True
            ignored.add(idx)
            continue
        if IGNORE_END_RE.search(line):
            in_ignore = False
            ignored.add(idx)
            continue
        if in_ignore:
            ignored.add(idx)
            continue
        if skip_next:
            ignored.add(idx)
            skip_next = False
        if IGNORE_NEXT_RE.search(line):
            ignored.add(idx)
            skip_next = True
        elif IGNORE_LINE_RE.search(line):
            ignored.add(idx)
    return ignored


def _clean_inline(line):
    """剔除单行内的行内代码、Markdown 链接路径与裸 URL。"""
    line = INLINE_CODE_RE.sub(_blank, line)
    line = MD_LINK_RE.sub(_blank_link_target, line)
    line = URL_RE.sub(_blank, line)
    return line


def preprocess_markdown(text):
    """预处理 Markdown 文本，返回与原行一一对应的空格化行列表。"""
    raw_lines = text.split("\n")
    ignored = _apply_ignore_directives(raw_lines)

    # 识别顶部 YAML `frontmatter`（第 1 行须为 `---`，且存在闭合 `---` 或 `...`）
    fm_end = -1
    if raw_lines and raw_lines[0].strip() == "---":
        for idx in range(1, len(raw_lines)):
            if raw_lines[idx].strip() in ("---", "..."):
                fm_end = idx
                break

    # 先将跨行或单行 `HTML` 注释整体替换为空格（保留其中的换行符确保行数不变）
    def _blank_html_comment(m):
        return "".join("\n" if ch == "\n" else " " for ch in m.group(0))

    no_comment_lines = HTML_COMMENT_RE.sub(_blank_html_comment, text).split("\n")

    out = []
    fence_char, fence_len = "", 0
    for idx, line in enumerate(no_comment_lines):
        if idx <= fm_end or idx in ignored:
            out.append(" " * len(line))
            continue
        m_fence = FENCE_OPEN_RE.match(line)
        if not fence_char:
            if m_fence:
                marker = m_fence.group(1)
                fence_char, fence_len = marker[0], len(marker)
                out.append(" " * len(line))
                continue
        else:
            if m_fence:
                marker = m_fence.group(1)
                if marker[0] == fence_char and len(marker) >= fence_len and not line[m_fence.end():].strip():
                    fence_char, fence_len = "", 0
            out.append(" " * len(line))
            continue

        line = MD_REF_DEF_RE.sub(_blank_ref_def, line)
        out.append(_clean_inline(line))
    return out


def _extract_hash_comments(raw_lines):
    """从 # 注释风格源码中仅提取注释文本，其余位置替换为空格。"""
    out = []
    for line in raw_lines:
        buf = [" "] * len(line)
        in_sq = in_dq = escaped = False
        for i, ch in enumerate(line):
            if escaped:
                escaped = False
                continue
            if ch == "\\" and (in_sq or in_dq):
                escaped = True
                continue
            if ch == "'" and not in_dq:
                in_sq = not in_sq
            elif ch == '"' and not in_sq:
                in_dq = not in_dq
            elif ch == "#" and not in_sq and not in_dq:
                for k in range(i + 1, len(line)):
                    buf[k] = line[k]
                break
        out.append("".join(buf))
    return out


def _extract_python_comments(text):
    """从 Python 源码中精确提取 `#` 注释与模块/类/函数 `docstring`，跳过普通字符串字面量。"""
    raw_lines = text.split("\n")
    grid = [[" "] * len(line) for line in raw_lines]

    def _copy_span(s_line, s_col, e_line, e_col):
        for ln in range(s_line, e_line + 1):
            row = raw_lines[ln - 1]
            c_start = s_col if ln == s_line else 0
            c_end = e_col if ln == e_line else len(row)
            for col in range(max(0, c_start), min(len(row), c_end)):
                grid[ln - 1][col] = row[col]

    # 1. 用 `AST` 定位真正的模块/类/函数 `docstring`（不提取业务字符串与界面文案）
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return _extract_hash_comments(raw_lines)

    def _visit_docstrings(node):
        body = getattr(node, "body", None)
        if body and isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            first = body[0]
            if (
                isinstance(first, ast.Expr)
                and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)
                and getattr(first, "end_lineno", None) is not None
            ):
                _copy_span(first.lineno, first.col_offset, first.end_lineno, first.end_col_offset)
                # 抹掉首尾引号本身，避免三引号干扰英文词识别
                for q_ln in (first.lineno - 1, first.end_lineno - 1):
                    row_str = "".join(grid[q_ln])
                    row_str = re.sub(r'^[rRuUfFbB]*("""|\'\'\'|"|\')|("""|\'\'\'|"|\')$', _blank, row_str)
                    grid[q_ln] = list(row_str)
        for child in ast.iter_child_nodes(node):
            _visit_docstrings(child)

    _visit_docstrings(tree)

    # 2. 用 `tokenize` 提取所有 `#` 注释
    try:
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        for tok_type, tok_str, (s_ln, s_col), (e_ln, _), _ in tokens:
            if tok_type == tokenize.COMMENT:
                # 跳过开头的 '#' 号本身
                _copy_span(s_ln, s_col + 1, e_ln, s_col + len(tok_str))
    except (tokenize.TokenError, IndentationError):
        return _extract_hash_comments(raw_lines)

    return ["".join(row) for row in grid]


def _extract_slash_comments(text):
    """从 // 与 /* */ 风格源码中仅提取注释文本，跳过各类字符串字面量。"""
    n = len(text)
    buf = ["\n" if ch == "\n" else " " for ch in text]
    i = 0
    state = "code"  # code | sq | dq | bt | line_cmt | block_cmt
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if state == "code":
            if ch == "/" and nxt == "/":
                state = "line_cmt"
                i += 2
                continue
            if ch == "/" and nxt == "*":
                state = "block_cmt"
                i += 2
                continue
            if ch == "'":
                state = "sq"
            elif ch == '"':
                state = "dq"
            elif ch == "`":
                state = "bt"
            i += 1
        elif state in ("sq", "dq", "bt"):
            quote = "'" if state == "sq" else ('"' if state == "dq" else "`")
            if ch == "\\":
                i += 2
                continue
            if ch == quote or (ch == "\n" and state != "bt"):
                state = "code"
            i += 1
        elif state == "line_cmt":
            if ch == "\n":
                state = "code"
            else:
                buf[i] = ch
            i += 1
        elif state == "block_cmt":
            if ch == "*" and nxt == "/":
                state = "code"
                i += 2
                continue
            if ch != "\n":
                # 块注释每行前导的修饰性 '*' 置为空格，避免干扰分段
                buf[i] = ch
            i += 1
    return "".join(buf).split("\n")


def preprocess(text, mode="markdown"):
    """按文件模式提取待检文本并剔除行内代码、URL 与忽略区间，返回逐行结果。"""
    if mode == "markdown":
        return preprocess_markdown(text)

    raw_lines = text.split("\n")
    ignored = _apply_ignore_directives(raw_lines)
    if mode == "python":
        extracted = _extract_python_comments(text)
    elif mode == "hash":
        extracted = _extract_hash_comments(raw_lines)
    else:
        extracted = _extract_slash_comments(text)

    out = []
    fence_char, fence_len = "", 0
    for idx, line in enumerate(extracted):
        if idx in ignored:
            out.append(" " * len(line))
            continue
        stripped = line.lstrip(" *\t")
        m_fence = FENCE_OPEN_RE.match(stripped)
        if not fence_char:
            if m_fence:
                marker = m_fence.group(1)
                fence_char, fence_len = marker[0], len(marker)
                out.append(" " * len(line))
                continue
        else:
            if m_fence:
                marker = m_fence.group(1)
                if marker[0] == fence_char and len(marker) >= fence_len:
                    fence_char, fence_len = "", 0
            out.append(" " * len(line))
            continue
        out.append(_clean_inline(line))
    return out


class Rules:
    """从数据目录加载的检查规则集合。"""

    def __init__(self):
        self.terms = []       # [(原词, 编译正则, 级别, 建议替换)]
        self.patterns = []    # [(编译正则, 级别, 建议替换)]
        self.whitelist = set()

    def load(self, data_dir, quiet=False):
        """读取三个数据文件；缺失时打印警告（`quiet` 时静默）并跳过对应检查。"""
        self._load_terms(data_dir / "banned_terms.tsv", quiet)
        self._load_patterns(data_dir / "banned_patterns.txt", quiet)
        self._load_whitelist(data_dir / "en_whitelist.txt", quiet)

    def _load_terms(self, path, quiet):
        if not path.is_file():
            if not quiet:
                print(f"警告: 缺失 {path}，跳过生造词/禁用词检查", file=sys.stderr)
            return
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            cols = line.split("\t")
            if len(cols) < 4 or cols[1] not in ("block", "warn"):
                print(
                    f"警告: {path.name} 条目格式不符（需四列 Tab 分隔，级别为 block/warn）: {raw}",
                    file=sys.stderr,
                )
                continue
            word, level, advice = cols[0], cols[1], cols[2]
            if word.isascii():
                pat = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(word)}(?![A-Za-z0-9_])", re.IGNORECASE)
            else:
                pat = re.compile(re.escape(word), re.IGNORECASE)
            self.terms.append((word, pat, level, advice))

    def _load_patterns(self, path, quiet):
        if not path.is_file():
            if not quiet:
                print(f"警告: 缺失 {path}，跳过禁用句式检查", file=sys.stderr)
            return
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            cols = line.split("\t")
            expr = cols[0].strip()
            level = cols[1].strip() if len(cols) >= 2 and cols[1].strip() else "block"
            advice = cols[2].strip() if len(cols) >= 3 and cols[2].strip() else "删除或改写该句式"
            if level not in ("block", "warn"):
                print(f"警告: {path.name} 级别无效（须为 block 或 warn）: {raw}", file=sys.stderr)
                continue
            try:
                self.patterns.append((re.compile(expr), level, advice))
            except re.error as exc:
                print(f"警告: {path.name} 正则无法编译，已跳过: {expr} ({exc})", file=sys.stderr)

    def _load_whitelist(self, path, quiet):
        if not path.is_file():
            if not quiet:
                print(f"警告: 缺失 {path}，中英混杂检查将报出所有英文词", file=sys.stderr)
            return
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip().lower()
            if line and not line.startswith("#"):
                self.whitelist.add(line)


def _match_terms_in_line(line, rules):
    """匹配单行内的生造词/禁用词，重叠位置优先保留高级别与更长词条。"""
    candidates = []
    for word, pat, level, advice in rules.terms:
        prio = 0 if level == "block" else 1
        for m in pat.finditer(line):
            s, e = m.span()
            candidates.append((prio, -(e - s), s, e, word, level, advice))
    if not candidates:
        return [], []

    candidates.sort()
    chosen = []
    occupied = []
    seen_words = set()
    for prio, neg_len, s, e, word, level, advice in candidates:
        if any(not (e <= os or s >= oe) for os, oe in occupied):
            continue
        occupied.append((s, e))
        if word not in seen_words:
            seen_words.add(word)
            chosen.append((s, level, CAT_TERM, word, advice))
    chosen.sort(key=lambda item: item[0])
    return [(lv, cat, w, adv) for _, lv, cat, w, adv in chosen], occupied


def check_line(line, rules):
    """对预处理后的单行执行生造词、禁用句式、单行句法与中英混杂检查。"""
    issues = []

    # ① 生造词/禁用词（含重叠去重）
    term_issues, term_spans = _match_terms_in_line(line, rules)
    issues.extend(term_issues)

    # ② 禁用与受限句式：逐条正则匹配，每行每条只报一次
    for pat, level, advice in rules.patterns:
        m = pat.search(line)
        if m and m.group(0):
            shown = m.group(0).strip()[:30]
            issues.append((level, CAT_PAT, shown, advice))

    # ⑤-1 句法信号：弱动词 + 名词化搭配
    for m in WEAK_VERB_RE.finditer(line):
        noun = m.group(1)
        issues.append((
            "warn",
            CAT_SYN,
            m.group(0),
            f"弱动词搭配：建议直接将「{noun}」作动词使用，删去前面的「进行/作出…」",
        ))

    # ⑤-2 句法信号：单分句内连续出现 4 个及以上「的」
    for clause in CLAUSE_SPLIT_RE.split(line):
        de_count = clause.count("的")
        if de_count >= 4:
            shown = re.sub(r"\s+", " ", clause.strip())[:30]
            shown += "…" if len(clause.strip()) > 30 else ""
            issues.append((
                "warn",
                CAT_SYN,
                shown,
                f"单分句含 {de_count} 个「的」，定语过长，建议拆成短句或改为主动表述",
            ))

    # ④ 中英混杂：先将数值单位与标准版本号替换为空格，再跳过已被生造词命中的区间
    masked_line = NUM_UNIT_RE.sub(_blank, line)
    masked_line = SEMVER_RE.sub(_blank, masked_line)
    seen = set()
    for m in WORD_RE.finditer(masked_line):
        s, e = m.span()
        if any(not (e <= ts or s >= te) for ts, te in term_spans):
            continue
        word = m.group(0)
        if word.lower() in rules.whitelist or word in seen:
            continue
        i = s - 1
        while i >= 0 and masked_line[i] in " \t":
            i -= 1
        j = e
        while j < len(masked_line) and masked_line[j] in " \t":
            j += 1
        near_cjk = (
            (i >= 0 and CJK_ADJ_RE.match(masked_line[i]))
            or (j < len(masked_line) and CJK_ADJ_RE.match(masked_line[j]))
        )
        if near_cjk:
            seen.add(word)
            issues.append((
                "warn",
                CAT_MIX,
                word,
                "不在白名单：文件名/标识符/命令名可用反引号包裹（行内代码不检查）；"
                "沿用用户和项目术语，仅对目标读者不熟悉且必要的术语加解释；"
                "不要自行加入白名单，确属通行术语请向用户建议",
            ))
    return issues


def _iter_paragraphs(raw_lines, clean_lines, mode):
    """将连续正文/注释行合并为段落，返回 [(段文本, [每字符对应的行号])]。"""
    paragraphs = []
    cur_chars = []
    cur_lines = []

    def _flush():
        if cur_chars:
            paragraphs.append(("".join(cur_chars), list(cur_lines)))
            cur_chars.clear()
            cur_lines.clear()

    for idx, clean in enumerate(clean_lines):
        lineno = idx + 1
        if not clean.strip():
            _flush()
            continue
        raw = raw_lines[idx] if idx < len(raw_lines) else clean
        if mode == "markdown" and MD_BLOCK_START_RE.match(raw):
            _flush()
            # 表格行各单元格独立，不跨格合并长句，按行单独作为片段，并把 '|' 视为分隔符
            if raw.lstrip().startswith("|"):
                cell_line = raw_to_table_clean(raw, clean)
                paragraphs.append((cell_line, [lineno] * len(cell_line)))
                continue
        elif mode != "markdown" and COMMENT_LIST_START_RE.match(clean):
            _flush()
        if cur_chars:
            cur_chars.append(" ")
            cur_lines.append(lineno)
        cur_chars.extend(clean)
        cur_lines.extend([lineno] * len(clean))
    _flush()
    return paragraphs


def raw_to_table_clean(raw, clean):
    """将 Markdown 表格行的单元格分隔符替换为句末分号以便独立统计各格字数。"""
    chars = list(clean)
    for i, ch in enumerate(raw):
        if ch == "|" and i < len(chars):
            chars[i] = "；"
    return "".join(chars)


def check_paragraphs(raw_lines, clean_lines, mode, max_len):
    """在段落级别执行跨行超长句检查与全文否定对比句式密度检查。"""
    issues = []
    contrast_count = 0

    for para_text, line_map in _iter_paragraphs(raw_lines, clean_lines, mode):
        # ③ 超长句检查（支持跨软换行统计）
        pos = 0
        for m in SENT_SPLIT_RE.finditer(para_text):
            seg = para_text[pos:m.start()]
            _check_long_segment(seg, pos, line_map, max_len, issues)
            pos = m.end()
        if pos < len(para_text):
            _check_long_segment(para_text[pos:], pos, line_map, max_len, issues)

        # ⑤-3 全文否定对比句式密度（允许 1 处纠正真实误解，第 2 处起告警）
        for m in NEG_CONTRAST_RE.finditer(para_text):
            contrast_count += 1
            if contrast_count >= 2:
                lineno = line_map[m.start()] if m.start() < len(line_map) else 1
                shown = re.sub(r"\s+", " ", m.group(0).strip())[:30]
                issues.append((
                    lineno,
                    "warn",
                    CAT_SYN,
                    shown,
                    f"全文多次使用否定对比句式（第 {contrast_count} 处）；非纠正真实误解时请直接陈述正面事实，删去否定半句",
                ))
    return issues


def _check_long_segment(seg, start_offset, line_map, max_len, issues):
    """检查单个分句汉字数是否超过阈值，并定位该句首个汉字所在行号。"""
    cjk_matches = list(CJK_IDEO_RE.finditer(seg))
    n = len(cjk_matches)
    if n <= max_len:
        return
    first_cjk_idx = start_offset + cjk_matches[0].start()
    lineno = line_map[first_cjk_idx] if first_cjk_idx < len(line_map) else 1
    stripped = re.sub(r"\s+", " ", seg.strip())
    shown = stripped[:30] + ("…" if len(stripped) > 30 else "")
    issues.append((
        lineno,
        "warn",
        CAT_LONG,
        shown,
        f"该句含 {n} 个汉字，超过 {max_len}，请按语义拆分短句",
    ))


def check_text(text, rules, max_len, mode="markdown"):
    """对整段文本执行检查，返回 [(行号, 级别, 类别, 命中, 建议)]。"""
    raw_lines = text.split("\n")
    clean_lines = preprocess(text, mode=mode)
    issues = []
    for no, line in enumerate(clean_lines, 1):
        for level, cat, hit, advice in check_line(line, rules):
            issues.append((no, level, cat, hit, advice))
    issues.extend(check_paragraphs(raw_lines, clean_lines, mode, max_len))

    cat_order = {cat: idx for idx, cat in enumerate(ALL_CATS)}
    issues.sort(key=lambda item: (item[0], 0 if item[1] == "block" else 1, cat_order.get(item[2], 99)))
    return issues


def print_stats(stats):
    """打印各类命中统计。`stats` 为 `{(级别, 类别): 数量}`。"""
    if not stats:
        print("检查完成: 无命中")
        return
    print("---- 统计 ----")
    block_n = warn_n = 0
    for level in ("block", "warn"):
        for cat in ALL_CATS:
            n = stats.get((level, cat), 0)
            if n:
                print(f"[{level.upper()}][{cat}] {n}")
            if level == "block":
                block_n += n
            else:
                warn_n += n
    print(f"共 {block_n + warn_n} 条命中: BLOCK {block_n}, WARN {warn_n}")


def run_self_test(script_dir):
    """内置自检：验证五类检查、多种过滤模式及真实数据文件完整性。"""
    top_dir = script_dir.parent
    data_dir = top_dir / "data" / ".selftest_tmp"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "banned_terms.tsv").write_text(
        "\n".join([
            "收束\tblock\t结束\t自检用生造词",
            "接住\tblock\t处理\t自检重叠短词",
            "稳稳接住\tblock\t正确处理\t自检重叠长词",
            "PoC\tblock\t概念验证\t自检英文大小写与词边界",
            "兜底\twarn\t默认处理\t自检口语词",
        ]) + "\n",
        encoding="utf-8",
    )
    (data_dir / "banned_patterns.txt").write_text(
        "\n".join([
            "先给个判断",
            "如果你需要.{0,4}我还可以\tblock\t删掉客套追问",
            "值得注意的是\twarn\t删掉铺垫套话",
        ]) + "\n",
        encoding="utf-8",
    )
    (data_dir / "en_whitelist.txt").write_text("redis\npid\n", encoding="utf-8")

    md_sample = "\n".join([
        "---",
        "name: frontmatter_ghost",
        "description: 收束 should be ignored in frontmatter",
        "---",
        "第一段先给个判断，这里把流程收束之后封存，并稳稳接住请求。",
        "完成 poc 验证，训练了 3 个 epoch 耗时 500ms，兼容 v1.2.0 版本。",
        "启用 finalizer 兜底，详见[配置指南](docs/config-guide.md)。",
        "值得注意的是，客户端进行了参数的校验，修改了复杂的系统的底层的核心的逻辑。",
        "这不是网络抖动，而是连接池耗尽。换个角度看，这是配置问题，而不是代码缺陷。",
        "这一句跨行特别长：" + "数" * 35,
        "紧接着软换行继续写" + "字" * 35 + "然后结束。",
        "服务用 redis 和 pid 记录状态。",
        "<!-- shuorenhua-ignore-start -->",
        "日志示例：收束 ignored_block_word",
        "<!-- shuorenhua-ignore-end -->",
        "```text",
        "代码块里的 收束 ghostword 不检查",
        "```",
        "行内 `inlineghost 收束` 与 http://example.com/urlghost 一并跳过。",
    ])

    py_sample = "\n".join([
        '"""模块说明：这里先给个判断。"""',
        "",
        "def run():",
        '    ui_label = "界面文案收束 button_text 不检查"',
        "    # 注释里写了收束和 strayword",
        "    return ui_label",
    ])

    ts_sample = "\n".join([
        'const msg = "日志输出 收束 ui_word";',
        "// 单行注释里的收束",
        "/* 块注释里的 先给个判断 */",
    ])

    rules = Rules()
    rules.load(data_dir, quiet=True)
    md_issues = check_text(md_sample, rules, 60, mode="markdown")
    py_issues = check_text(py_sample, rules, 60, mode="python")
    ts_issues = check_text(ts_sample, rules, 60, mode="slash")

    def has(issue_list, level, cat, hit=None):
        return any(
            lv == level and c == cat and (hit is None or h == hit)
            for _, lv, c, h, _ in issue_list
        )

    checks = [
        ("YAML frontmatter 内不误报", not has(md_issues, "block", CAT_TERM, "frontmatter_ghost") and sum(1 for ln, *_ in md_issues if ln <= 4) == 0),
        ("生造词 block 命中「收束」且忽略区/代码块外只报一次",
         sum(1 for _, lv, c, h, _ in md_issues if lv == "block" and c == CAT_TERM and h == "收束") == 1),
        ("重叠生造词「稳稳接住」不重复报「接住」",
         has(md_issues, "block", CAT_TERM, "稳稳接住") and not has(md_issues, "block", CAT_TERM, "接住")),
        ("英文禁用词 PoC 大小写不敏感命中 poc 且不重复报混杂",
         has(md_issues, "block", CAT_TERM, "PoC") and not has(md_issues, "warn", CAT_MIX, "poc")),
        ("英文禁用词 PoC 词边界保护不误伤 epoch",
         has(md_issues, "warn", CAT_MIX, "epoch") and sum(1 for _, _, c, h, _ in md_issues if c == CAT_TERM and h == "PoC") == 1),
        ("数值单位 500ms 与版本号 v1.2.0 不报中英混杂",
         not has(md_issues, "warn", CAT_MIX, "ms") and not has(md_issues, "warn", CAT_MIX, "v1.2.0")),
        ("Markdown 链接路径不报混杂，正文 finalizer 正常告警",
         has(md_issues, "warn", CAT_MIX, "finalizer") and not has(md_issues, "warn", CAT_MIX, "docs")),
        ("禁用句式支持 block 与 warn 两级",
         has(md_issues, "block", CAT_PAT, "先给个判断") and has(md_issues, "warn", CAT_PAT, "值得注意的是")),
        ("句法检查命中弱动词搭配与多「的」长定语",
         has(md_issues, "warn", CAT_SYN, "进行了参数的校验") and any(c == CAT_SYN and "个「的」" in adv for _, _, c, _, adv in md_issues)),
        ("全文第 2 处否定对比句式触发句法告警",
         any(c == CAT_SYN and "否定对比句式" in adv for _, _, c, _, adv in md_issues)),
        ("跨软换行超长句准确检出", has(md_issues, "warn", CAT_LONG)),
        ("shuorenhua-ignore 块内文本跳过检查", not has(md_issues, "warn", CAT_MIX, "ignored_block_word")),
        ("白名单、代码块、行内代码与 URL 均不误报",
         not has(md_issues, "warn", CAT_MIX, "redis")
         and not has(md_issues, "warn", CAT_MIX, "ghostword")
         and not has(md_issues, "warn", CAT_MIX, "inlineghost")
         and not has(md_issues, "warn", CAT_MIX, "urlghost")),
        ("Python 模式提取 docstring 与 # 注释，跳过业务字符串",
         has(py_issues, "block", CAT_PAT, "先给个判断")
         and has(py_issues, "block", CAT_TERM, "收束")
         and has(py_issues, "warn", CAT_MIX, "strayword")
         and not has(py_issues, "warn", CAT_MIX, "button_text")),
        ("C/TS 斜杠注释模式提取 // 与 /* */，跳过代码字符串",
         has(ts_issues, "block", CAT_TERM, "收束")
         and has(ts_issues, "block", CAT_PAT, "先给个判断")
         and not has(ts_issues, "warn", CAT_MIX, "ui_word")),
    ]

    # 额外校验真实 `data/` 与 `SKILL.md` 的一致性（若文件存在）
    real_data = top_dir / "data"
    skill_md = top_dir / "SKILL.md"
    if (real_data / "banned_terms.tsv").is_file() and skill_md.is_file():
        real_rules = Rules()
        real_rules.load(real_data, quiet=False)
        skill_content = skill_md.read_text(encoding="utf-8")
        missing_blocks = [
            w for w, _, lv, _ in real_rules.terms
            if lv == "block" and w.lower() not in skill_content.lower()
        ]
        checks.append((
            "真实词表全部 block 词已同步写入 SKILL.md" + (f"（缺失: {missing_blocks}）" if missing_blocks else ""),
            len(missing_blocks) == 0,
        ))

    failed = 0
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
        failed += 0 if ok else 1

    # 清理自检临时目录
    for f in data_dir.iterdir():
        f.unlink()
    data_dir.rmdir()
    if not any((top_dir / "data").iterdir()):
        (top_dir / "data").rmdir()
    print(f"self-test: {len(checks) - failed}/{len(checks)} 项通过")
    return 1 if failed else 0


def build_parser():
    parser = argparse.ArgumentParser(
        description="中文文本「不说人话」检查器：生造词、禁用句式、句法信号、超长句、中英混杂"
    )
    parser.add_argument("files", nargs="*", help="待检查的文档或源码文件（可多个）")
    parser.add_argument("--stdin", action="store_true", help="从标准输入读取，路径显示为 <stdin>")
    parser.add_argument(
        "--mode",
        choices=("auto", "markdown", "python", "hash", "slash"),
        default="auto",
        help="输入解析模式（默认 auto 按文件扩展名识别 Markdown 或源码注释）",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="数据目录（默认为脚本所在目录下 ../data）",
    )
    parser.add_argument(
        "--max-len",
        type=int,
        default=60,
        help="超长句的 CJK 汉字数阈值（默认 60）",
    )
    parser.add_argument("--self-test", action="store_true", help="运行内置自检后退出")
    parser.add_argument("--exit-zero", action="store_true", help="即使有 BLOCK 命中也返回退出码 0")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    script_dir = Path(__file__).resolve().parent
    if args.self_test:
        return run_self_test(script_dir)
    if not args.files and not args.stdin:
        parser.error("请提供待检查文件，或使用 --stdin 读取标准输入")

    rules = Rules()
    rules.load(args.data_dir or script_dir.parent / "data")

    sources, read_fail = [], False
    if args.stdin:
        sources.append(("<stdin>", sys.stdin.read(), detect_mode("<stdin>", args.mode)))
    for p in args.files:
        path = Path(p)
        if not path.is_file():
            print(f"错误: 无法读取文件: {p}", file=sys.stderr)
            read_fail = True
            continue
        sources.append((
            str(p),
            path.read_text(encoding="utf-8", errors="replace"),
            detect_mode(str(p), args.mode),
        ))

    stats, block_total = {}, 0
    for path, text, mode in sources:
        for no, level, cat, hit, advice in check_text(text, rules, args.max_len, mode=mode):
            print(f"{path}:{no}: [{level.upper()}][{cat}] {hit} -> {advice}")
            stats[(level, cat)] = stats.get((level, cat), 0) + 1
            if level == "block":
                block_total += 1
    print_stats(stats)

    if read_fail or (block_total and not args.exit_zero):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
