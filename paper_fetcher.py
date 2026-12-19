"""
心泉科研生态系统 — 基线纠察员专用「目标论文强制拉取与防幻觉校验」模块。

铁律：
  基线纠察员在查找已有方法、竞品基线或相关工作时，必须先将目标论文原文/PDF
  拉取至本地 paper_vault/ 并计算 SHA-256 校验和，严禁仅凭模型记忆引用或产生幻觉！
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from typing import Optional

from models import FetchedPaper, new_id, utc_now_iso


_LEGACY_ARCHIVES = (
    "astro-ph|cond-mat|cs|econ|eess|gr-qc|hep-ex|hep-lat|hep-ph|hep-th|"
    "math|math-ph|nlin|nucl-ex|nucl-th|physics|q-bio|q-fin|quant-ph|stat|"
    "adap-org|alg-geom|ao-sci|atom-ph|bayes-an|chao-dyn|chem-ph|cmp-lg|"
    "comp-gas|dg-ga|funct-an|mtrl-th|patt-sol|plasm-ph|q-alg|solv-int|supr-con"
)
ARXIV_ID_RE = re.compile(
    rf"(?<![A-Za-z0-9._-])((?:(?:{_LEGACY_ARCHIVES})(?:\.[A-Z]{{2}})?/\d{{7}}|\d{{2}}(?:0[1-9]|1[0-2])\.\d{{4,5}})(?:v\d+)?)(?![0-9])",
    re.IGNORECASE,
)


def normalize_arxiv_id(raw: str) -> str:
    if not isinstance(raw, str) or ".." in raw or "\\" in raw:
        raise ValueError(f"INVALID_ARXIV_ID: 非法 arXiv 编号（含非法类型或路径穿越字符）：{raw!r}")
    m = ARXIV_ID_RE.search(raw)
    if not m:
        raise ValueError(f"INVALID_ARXIV_ID: 无法解析合法的 arXiv 编号：{raw!r}")
    return m.group(1)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


ARXIV_NS = {
    "a": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
}

VALID_ACCEPTANCE_STATUSES = {
    "ACCEPTED",
    "UNDER_REVIEW",
    "PREPRINT_UNREVIEWED",
    "STATUS_UNVERIFIED",
}

_UNDER_REVIEW_RE = re.compile(
    r"\b(?:under\s+review|submitted\s+(?:to|for)|resubmitted\s+to|in\s+submission|under\s+submission|in\s+preparation\s+for|currently\s+under\s+review|accepted\s+for\s+review|accepted\s+with\s+(?:major|minor)\s+revisions?|accepted\s+in\s+principle|conditionally\s+accepted|reviewing|(?:neurips|nips|icml|iclr|aistats|uai|colt|alt|acl|emnlp|naacl|colm|cvpr|iccv|eccv|aaai|ijcai|mlsys|osdi|sosp|eurosys|nsdi|asplos|isca|micro|hpca|sc|kdd|www|sigir|sigmod|vldb|sigcomm|tmlr|jmlr|pmlr)\s*(?:['’]?(?:20\d{2}|\d{2}))?\s+submission)\b",
    re.IGNORECASE,
)
_NEGATED_ACCEPT_RE = re.compile(
    r"\b(?:(?:not|never|hasn['’]t|haven['’]t|isn['’]t|wasn['’]t|weren['’]t|won['’]t|wouldn['’]t|cannot|can['’]t)\s+(?:yet\s+|been\s+|be\s+|likely\s+to\s+be\s+|previously\s+|officially\s+|formally\s+)?(?:accepted|published|camera[- ]ready)|no\s+(?:longer\s+)?accept(?:ed|ance)|(?:if|upon)\s+accept(?:ed|ance)|(?:awaiting|pending)\s+acceptance|(?:rejected|withdrawn|retracted|desk[- ]?rejected)(?:\s+(?:from|at|by))?)\b",
    re.IGNORECASE,
)
_EXPLICIT_ACCEPT_RE = re.compile(
    r"(?<!\bnot\s)(?<!\bnever\s)(?<!\byet\s)\b(?:accepted\s+(?:at|to|by|in|for(?!\s+review\b))|published\s+(?:at|in|as)|to\s+appear\s+(?:in|at)|appears\s+in|proceedings\s+of|camera[- ]ready)\b",
    re.IGNORECASE,
)
_ARTIFACT_PUBLISH_RE = re.compile(
    r"\b(?:code|source|implementation|repo(?:sitory)?|weights?|checkpoints?|models?|datasets?|benchmarks?|appendix|demo|scripts?|data|materials?)\s+(?:(?:is|are|was|were|will\s+be|has\s+been|have\s+been|can\s+be|also)\s+)*published\s+(?:at|in|as)\b"
    r"|\bpublished\s+(?:at|in)\s+(?:https?://)?(?:www\.)?(?:github|gitlab|huggingface|hf\.co|zenodo|figshare|kaggle)\b",
    re.IGNORECASE,
)
_NON_VENUE_DOI_PREFIXES = (
    "10.48550/",
    "10.5281/zenodo.",
    "10.17605/osf.io",
    "10.31219/osf.io",
    "10.1101/",
    "10.2139/ssrn.",
    "10.21203/rs.",
    "10.20944/preprints",
    "10.6084/m9.figshare.",
)
_VENUE_YEAR_RE = re.compile(
    r"\b((?:NeurIPS|NIPS|ICML|ICLR|AISTATS|UAI|COLT|ALT|ACL|EMNLP|NAACL|COLM|CVPR|ICCV|ECCV|AAAI|IJCAI|MLSys|EuroMLSys|OSDI|SOSP|EuroSys|NSDI|ATC|FAST|ASPLOS|ISCA|MICRO|HPCA|SC|PPoPP|PACT|CGO|DAC|ISSCC|VLSI|KDD|WWW|SIGIR|SIGMOD|VLDB|SIGCOMM|PLDI|POPL|OOPSLA|ICRA|CoRL|RSS|TMLR|JMLR|PMLR|TPAMI|TAC|Nature|Science)(?:\s+(?:Workshop|Findings|Oral|Spotlight|Poster|Main))?(?:\s*['’]?(?:20\d{2}|\d{2}))?)\b",
    re.IGNORECASE,
)


def infer_acceptance_from_arxiv(
    *,
    comment: str = "",
    journal_ref: str = "",
    doi: str = "",
) -> dict[str, str]:
    """
    严格基于 arXiv 官方元数据（journal_ref / comment / doi）判定论文同行评审接收状态，
    绝不凭记忆猜测！无明确录用声明一律按未接收预印本或投稿在审标注，防止误导判断。
    """
    c = " ".join((comment or "").split())
    j = " ".join((journal_ref or "").split())
    d = " ".join((doi or "").split())

    if (
        j
        and not re.search(
            r"\b(?:arxiv|preprint|withdrawn|retracted|rejected|declined|unpublished|draft|technical\s+report|tech\.?\s*report|working\s+paper|manuscript|not\s+(?:yet\s+|been\s+)?accepted|under\s+review|in\s+preparation|submitted|submission)\b",
            j,
            re.IGNORECASE,
        )
        and not (c and re.search(r"\b(?:withdrawn|retracted)\b", c, re.IGNORECASE))
    ):
        return {
            "acceptance_status": "ACCEPTED",
            "accepted_venue": j[:120],
            "arxiv_comment": c,
            "journal_ref": j,
            "acceptance_evidence": f"arXiv 官方 <arxiv:journal_ref> 声明：{j}",
        }

    # 先拦截明确撤稿/拒稿/未录用声明（防 "Has not been accepted at ICML 2025" 或 "Accepted at NeurIPS 2025; later withdrawn/retracted" 误判为 ACCEPTED！）
    if c and _NEGATED_ACCEPT_RE.search(c):
        return {
            "acceptance_status": "PREPRINT_UNREVIEWED",
            "accepted_venue": "未接收（仅 arXiv 预印本）",
            "arxiv_comment": c,
            "journal_ref": j,
            "acceptance_evidence": f"arXiv 官方 <arxiv:comment> 含未录用/撤稿/拒稿声明：{c}",
        }

    # 先判断明确写明在审/投稿中（防止把 "Submitted to NeurIPS 2026"、"ICLR 2026 submission"、"Accepted for review" 误判为已接收！）
    if c and _UNDER_REVIEW_RE.search(c):
        return {
            "acceptance_status": "UNDER_REVIEW",
            "accepted_venue": "投稿在审（尚未接收）",
            "arxiv_comment": c,
            "journal_ref": j,
            "acceptance_evidence": f"arXiv 官方 <arxiv:comment> 标明在审：{c}",
        }

    # 再判定明确无否定/无撤稿/非在审的录用声明（剥离 "Code will be published at GitHub" / "Weights published at HuggingFace" 等非论文录用语境）
    c_no_artifact = _ARTIFACT_PUBLISH_RE.sub(" ", c) if c else ""
    if c_no_artifact and _EXPLICIT_ACCEPT_RE.search(c_no_artifact):
        vm = _VENUE_YEAR_RE.search(c_no_artifact)
        venue = vm.group(1) if vm else c[:100]
        return {
            "acceptance_status": "ACCEPTED",
            "accepted_venue": venue,
            "arxiv_comment": c,
            "journal_ref": j,
            "acceptance_evidence": f"arXiv 官方 <arxiv:comment> 声明已接收/发表：{c}",
        }

    # 若 comment 直接写会议+年份（如 "ICLR 2026" / "NeurIPS 2025 Oral"），且不含模板/格式/复现/基线/目标会议/投稿/拒稿/撤稿/在审词
    if c and not re.search(
        r"\b(?:preprint|rejected|withdrawn|retracted|submitted|submission|submitting|resubmitted|review|reviewers?|draft|working\s+paper|declined|denied|errat(?:a|um)|corrigend(?:a|um)|addend(?:a|um)|not|never|format|formatted|template|style|guidelines|anonymous|blind|pending|awaiting|consideration|preparation|reproduc\w*|baseline|target|prepared\s+for|written\s+for|paper\s+for|follow[- ]?up|following|extended\s+from|extended\s+abstract|based\s+on|comparison|rebuttal|survey\s+of|latex|intended|manuscript|comment(?:s|ary)?\s+on|response\s+to|appendix|supplement(?:ary|al)|originally\s+posted|tutorial|keynote|talk\s+at|preliminary|inspired\s+by)\b",
        c,
        re.IGNORECASE,
    ):
        vm = _VENUE_YEAR_RE.search(c)
        if vm and re.search(r"20\d{2}", vm.group(1)):
            return {
                "acceptance_status": "ACCEPTED",
                "accepted_venue": vm.group(1),
                "arxiv_comment": c,
                "journal_ref": j,
                "acceptance_evidence": f"arXiv 官方 <arxiv:comment> 标注会议：{c}",
            }

    d_low = d.lower()
    d_bare = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", d_low).strip()
    if d_bare and not any(d_bare.startswith(pfx) for pfx in _NON_VENUE_DOI_PREFIXES):
        return {
            "acceptance_status": "ACCEPTED",
            "accepted_venue": f"已出版 (DOI:{d})",
            "arxiv_comment": c,
            "journal_ref": j,
            "acceptance_evidence": f"arXiv 官方 <arxiv:doi> 外部出版 DOI：{d}",
        }

    ev = f"arXiv 无 journal_ref 且 comment 未声明录用（comment={c!r}）" if c else "arXiv 无 journal_ref 且无录用 comment（仅预印本）"
    return {
        "acceptance_status": "PREPRINT_UNREVIEWED",
        "accepted_venue": "未接收（仅 arXiv 预印本）",
        "arxiv_comment": c,
        "journal_ref": j,
        "acceptance_evidence": ev,
    }


def archive_verified_paper_local(
    *,
    vault_dir: str,
    arxiv_id: str,
    title: str,
    authors: list[str],
    venue_year: str,
    abstract_excerpt: str,
    extracted_metrics: list[str],
    key_hyperparams: list[str],
    fetched_by: str,
    raw_content: Optional[bytes] = None,
    code_repo_url: str = "",
    acceptance_status: str = "STATUS_UNVERIFIED",
    accepted_venue: str = "",
    arxiv_comment: str = "",
    journal_ref: str = "",
    acceptance_evidence: str = "",
) -> FetchedPaper:
    """将目标论文原文或经核验元数据原子落盘至本地论文实证库并生成 SHA-256 校验指纹（统一去版本号键与含接收状态字段）。"""
    clean_id = re.sub(r"v\d+$", "", normalize_arxiv_id(arxiv_id), flags=re.IGNORECASE)
    os.makedirs(vault_dir, exist_ok=True)
    source_url = f"https://arxiv.org/abs/{clean_id}"
    pdf_url = f"https://arxiv.org/pdf/{clean_id}.pdf"
    if acceptance_status not in VALID_ACCEPTANCE_STATUSES:
        acceptance_status = "STATUS_UNVERIFIED"

    file_id = clean_id.replace("/", "_")
    if raw_content is not None:
        if not isinstance(raw_content, (bytes, bytearray)) or len(raw_content) == 0:
            raise ValueError(f"EMPTY_RAW_CONTENT: 论文 {clean_id} 原始字节为空，拒绝标为 VERIFIED_LOCAL！")
        ext = "pdf" if raw_content.lstrip()[:5].startswith(b"%PDF-") else "txt"
        local_path = os.path.join(vault_dir, f"arxiv_{file_id}.{ext}")
        payload = bytes(raw_content)
    else:
        local_path = os.path.join(vault_dir, f"arxiv_{file_id}_verified.json")
        payload = json.dumps(
            {
                "arxiv_id": clean_id,
                "title": title,
                "authors": authors,
                "venue_year": venue_year,
                "source_url": source_url,
                "pdf_url": pdf_url,
                "abstract_excerpt": abstract_excerpt,
                "extracted_metrics": extracted_metrics,
                "key_hyperparams": key_hyperparams,
                "code_repo_url": code_repo_url,
                "acceptance_status": acceptance_status,
                "accepted_venue": accepted_venue,
                "arxiv_comment": arxiv_comment,
                "journal_ref": journal_ref,
                "acceptance_evidence": acceptance_evidence,
            },
            ensure_ascii=False,
            indent=2,
        ).encode("utf-8")

    tmp_path = f"{local_path}.{os.getpid()}.{os.urandom(4).hex()}.tmp"
    try:
        with open(tmp_path, "wb") as f:
            f.write(payload)
        os.replace(tmp_path, local_path)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise

    digest = sha256_bytes(payload)
    return FetchedPaper(
        paper_id=new_id("PAPER"),
        arxiv_id=clean_id,
        title=title,
        authors=list(authors),
        venue_year=venue_year,
        source_url=source_url,
        pdf_url=pdf_url,
        local_path=local_path,
        sha256=digest,
        size_bytes=len(payload),
        fetched_by=fetched_by,
        fetched_at=utc_now_iso(),
        fetch_status="VERIFIED_LOCAL",
        abstract_excerpt=abstract_excerpt,
        extracted_metrics=list(extracted_metrics),
        key_hyperparams=list(key_hyperparams),
        code_repo_url=code_repo_url,
        acceptance_status=acceptance_status,
        accepted_venue=accepted_venue,
        arxiv_comment=arxiv_comment,
        journal_ref=journal_ref,
        acceptance_evidence=acceptance_evidence,
    )


def fetch_paper_from_arxiv(
    *,
    arxiv_id: str,
    vault_dir: str,
    fetched_by: str,
    download_pdf: bool = True,
    timeout: int = 15,
) -> FetchedPaper:
    """
    真实联网从 arXiv Atom API + PDF 源拉取目标论文落盘至 vault_dir，
    校验 SHA-256 并严格提取同行评审接收状态（journal_ref / comment）。
    若无网络权限或远端不可达，会抛出明确异常，绝不静默编造！
    """
    clean_id = normalize_arxiv_id(arxiv_id)
    api_url = f"https://export.arxiv.org/api/query?id_list={clean_id}"
    req = urllib.request.Request(api_url, headers={"User-Agent": "XinquanResearchEcosystem/2.1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        xml_bytes = resp.read()

    root = ET.fromstring(xml_bytes)
    entry = None
    title = ""
    entry_id = ""
    for cand in root.findall("a:entry", ARXIV_NS):
        cand_title = " ".join((cand.findtext("a:title", default="", namespaces=ARXIV_NS) or "").split())
        cand_id = (cand.findtext("a:id", default="", namespaces=ARXIV_NS) or "").strip()
        if not cand_title or cand_title.lower() == "error" or "/api/errors" in cand_id.lower() or not ARXIV_ID_RE.search(cand_id):
            continue
        entry = cand
        title = cand_title
        entry_id = cand_id
        break
    if entry is None:
        raise ValueError(f"PAPER_NOT_FOUND_ON_ARXIV: arXiv 未返回 {clean_id} 的有效论文条目")
    summary = " ".join((entry.findtext("a:summary", default="", namespaces=ARXIV_NS) or "").split())
    published = (entry.findtext("a:published", default="", namespaces=ARXIV_NS) or "")[:4]
    comment = entry.findtext("arxiv:comment", default="", namespaces=ARXIV_NS) or ""
    journal_ref = entry.findtext("arxiv:journal_ref", default="", namespaces=ARXIV_NS) or ""
    doi = entry.findtext("arxiv:doi", default="", namespaces=ARXIV_NS) or ""
    acc = infer_acceptance_from_arxiv(comment=comment, journal_ref=journal_ref, doi=doi)
    authors = [
        " ".join((a.findtext("a:name", default="", namespaces=ARXIV_NS) or "").split())
        for a in entry.findall("a:author", ARXIV_NS)
    ]

    raw_bytes: Optional[bytes] = None
    if download_pdf:
        pdf_url = f"https://arxiv.org/pdf/{clean_id}.pdf"
        pdf_req = urllib.request.Request(pdf_url, headers={"User-Agent": "XinquanResearchEcosystem/2.2"})
        with urllib.request.urlopen(pdf_req, timeout=timeout) as pdf_resp:
            raw_bytes = pdf_resp.read()
        if not raw_bytes or len(raw_bytes) < 1024:
            raise RuntimeError(f"PAPER_PDF_INCOMPLETE: 拉取 {clean_id} PDF 内容异常过短")
        if not raw_bytes.lstrip()[:5].startswith(b"%PDF-"):
            raise RuntimeError(
                f"PAPER_PDF_INVALID_CONTENT: 拉取 {clean_id} 返回内容非合法 PDF（可能遭遇限流或返回 HTML 页面，禁止静默标为 VERIFIED_LOCAL）"
            )
    else:
        raw_bytes = xml_bytes

    base_arxiv_id = re.sub(r"v\d+$", "", clean_id, flags=re.IGNORECASE)
    return archive_verified_paper_local(
        vault_dir=vault_dir,
        arxiv_id=base_arxiv_id,
        title=title or f"arXiv:{clean_id}",
        authors=authors or ["Unknown"],
        venue_year=acc["accepted_venue"] if acc["acceptance_status"] == "ACCEPTED" else (f"arXiv {published}" if published else "arXiv"),
        abstract_excerpt=summary[:600],
        extracted_metrics=["已拉取 arXiv 原始全文，待逐表核验"],
        key_hyperparams=["已落盘原始文件，请对照原文复核超参"],
        fetched_by=fetched_by,
        raw_content=raw_bytes,
        acceptance_status=acc["acceptance_status"],
        accepted_venue=acc["accepted_venue"],
        arxiv_comment=acc["arxiv_comment"],
        journal_ref=acc["journal_ref"],
        acceptance_evidence=acc["acceptance_evidence"],
    )


def parse_arxiv_atom_entries(xml_bytes: bytes) -> list[dict]:
    """解析 arXiv Atom XML 响应，返回结构化论文元数据及严格核验后的接收状态字段。"""
    root = ET.fromstring(xml_bytes)
    results: list[dict] = []
    for entry in root.findall("a:entry", ARXIV_NS):
        raw_id = entry.findtext("a:id", default="", namespaces=ARXIV_NS) or ""
        if "/api/errors" in raw_id.lower():
            continue
        m = ARXIV_ID_RE.search(raw_id)
        if not m:
            continue
        arxiv_id = re.sub(r"v\d+$", "", m.group(1), flags=re.IGNORECASE)
        title = " ".join((entry.findtext("a:title", default="", namespaces=ARXIV_NS) or "").split())
        if not title or title.lower() == "error":
            continue
        summary = " ".join((entry.findtext("a:summary", default="", namespaces=ARXIV_NS) or "").split())
        published = (entry.findtext("a:published", default="", namespaces=ARXIV_NS) or "")[:10]
        updated = (entry.findtext("a:updated", default="", namespaces=ARXIV_NS) or "")[:10]
        comment = entry.findtext("arxiv:comment", default="", namespaces=ARXIV_NS) or ""
        journal_ref = entry.findtext("arxiv:journal_ref", default="", namespaces=ARXIV_NS) or ""
        doi = entry.findtext("arxiv:doi", default="", namespaces=ARXIV_NS) or ""
        acc = infer_acceptance_from_arxiv(comment=comment, journal_ref=journal_ref, doi=doi)
        authors = [
            " ".join((a.findtext("a:name", default="", namespaces=ARXIV_NS) or "").split())
            for a in entry.findall("a:author", ARXIV_NS)
        ]
        results.append(
            {
                "arxiv_id": arxiv_id,
                "title": title or f"arXiv:{arxiv_id}",
                "authors": authors or ["Unknown"],
                "published": published,
                "updated": updated,
                "venue_year": acc["accepted_venue"] if acc["acceptance_status"] == "ACCEPTED" else f"arXiv:{arxiv_id} ({published or 'latest'})",
                "abstract_excerpt": summary[:650],
                "source_url": f"https://arxiv.org/abs/{arxiv_id}",
                "pdf_url": f"https://arxiv.org/pdf/{arxiv_id}.pdf",
                **acc,
            }
        )
    return results


def fetch_arxiv_acceptance_batch(arxiv_ids: list[str], timeout: int = 20, batch_size: int = 20) -> dict[str, dict[str, str]]:
    """批量分块调用 arXiv Atom API 核查多篇论文的官方 comment / journal_ref 与接收状态（支持大批量且自动统一去版本号键）。"""
    clean_ids = list(dict.fromkeys(re.sub(r"v\d+$", "", normalize_arxiv_id(x), flags=re.IGNORECASE) for x in arxiv_ids))
    if not clean_ids:
        return {}
    out: dict[str, dict[str, str]] = {}
    if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < 1:
        raise ValueError(f"INVALID_BATCH_SIZE: batch_size 必须为 >= 1 的整数（当前 {batch_size!r}）！")
    step = batch_size
    for i in range(0, len(clean_ids), step):
        chunk = clean_ids[i : i + step]
        api_url = f"https://export.arxiv.org/api/query?id_list={','.join(chunk)}&max_results={len(chunk)}"
        req = urllib.request.Request(api_url, headers={"User-Agent": "XinquanResearchEcosystem/2.2"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            xml_bytes = resp.read()
        for e in parse_arxiv_atom_entries(xml_bytes):
            out[e["arxiv_id"]] = {
                "acceptance_status": e["acceptance_status"],
                "accepted_venue": e["accepted_venue"],
                "arxiv_comment": e["arxiv_comment"],
                "journal_ref": e["journal_ref"],
                "acceptance_evidence": e["acceptance_evidence"],
                "published": e["published"],
            }
    return out


def search_arxiv_live(
    *,
    query: str,
    max_results: int = 10,
    sort_by: str = "submittedDate",
    timeout: int = 15,
) -> list[dict]:
    """
    真实联网调用 arXiv Atom API 按最新提交时间检索目标方向论文。
    若网络不可达则抛出明确异常，绝不伪造搜索结果。
    """
    from urllib.parse import urlencode

    has_field_prefix = bool(re.search(r"\b(?:all|ti|abs|au|cat|co|jr|rn|id):", query))
    search_q = query if has_field_prefix else f"all:{query}"
    params = urlencode(
        {
            "search_query": search_q,
            "start": 0,
            "max_results": max(1, min(30, int(max_results))),
            "sortBy": sort_by,
            "sortOrder": "descending",
        }
    )
    api_url = f"https://export.arxiv.org/api/query?{params}"
    req = urllib.request.Request(api_url, headers={"User-Agent": "XinquanResearchEcosystem/2.1"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        xml_bytes = resp.read()
    return parse_arxiv_atom_entries(xml_bytes)


def verify_paper_grounding(paper: FetchedPaper, *, require_acceptance_verified: bool = False) -> tuple[bool, str]:
    """强校验目标论文是否已真实拉取到本地且哈希一致（防幻觉闸门，并支持强制校验接收状态已标明）。"""
    if paper.fetch_status != "VERIFIED_LOCAL":
        return False, f"论文 {paper.paper_id} ({paper.arxiv_id}) 状态为 {paper.fetch_status}，未完成本地拉取验真"
    if not paper.local_path or not os.path.isfile(paper.local_path):
        return False, f"论文 {paper.paper_id} ({paper.arxiv_id}) 本地文件不存在：{paper.local_path}"
    if not paper.sha256:
        return False, f"论文 {paper.paper_id} ({paper.arxiv_id}) 缺少 SHA-256 校验指纹"
    if os.path.getsize(paper.local_path) == 0:
        return False, f"论文 {paper.paper_id} ({paper.arxiv_id}) 本地文件为空 (0 字节)：{paper.local_path}"
    actual = sha256_file(paper.local_path)
    if actual != paper.sha256:
        return False, f"论文 {paper.paper_id} ({paper.arxiv_id}) 本地文件哈希不匹配（期望 {paper.sha256[:12]}，实际 {actual[:12]}）"
    if paper.local_path.lower().endswith(".pdf"):
        with open(paper.local_path, "rb") as f:
            head = f.read(1024)
        if not head.lstrip()[:5].startswith(b"%PDF-"):
            return False, f"论文 {paper.paper_id} ({paper.arxiv_id}) .pdf 文件头非合法 %PDF-（可能为 HTML 限流页或损坏文件）"
    if require_acceptance_verified:
        if paper.acceptance_status not in VALID_ACCEPTANCE_STATUSES or paper.acceptance_status == "STATUS_UNVERIFIED":
            return False, f"论文 {paper.paper_id} ({paper.arxiv_id}) 缺少明确接收状态标注（必须标明已接收顶会/在审/仅预印本）"
        if paper.acceptance_status == "ACCEPTED":
            av = (paper.accepted_venue or "").strip()
            if not av or any(tok in av.lower() for tok in ("未接收", "投稿在审", "preprint", "under review")):
                return False, f"论文 {paper.paper_id} ({paper.arxiv_id}) 标为 ACCEPTED 但 accepted_venue={av!r} 无效或自相矛盾"
    return True, "VERIFIED_LOCAL_OK"
