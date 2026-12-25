"""국세기본법상 세무조사 절차의 입력 사실과 시행 조문을 대조한다."""

from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator

from . import _tax_audit_text as source
from .periods import roll_deadline

Issue = Literal["중복조사", "사전통지", "연기", "기간연장", "범위확대", "결과통지"]
Count = Annotated[int, Field(strict=True, ge=0)]
PositiveCount = Annotated[int, Field(strict=True, gt=0)]


class AuditPeriod(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tax: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] = Field(
        description="정식 세목명. 같은 세목에는 같은 이름 사용"
    )
    start: date
    end: date

    @model_validator(mode="after")
    def ordered(self):
        if self.end < self.start:
            raise ValueError("과세기간 종료일이 시작일보다 앞섭니다.")
        return self


class PriorAudit(AuditPeriod):
    exception: Literal[
        "명백한 탈루자료", "거래상대방 조사 필요", "복수 과세기간 오류",
        "주문 범위 내 재조사 결정", "직무 관련 금품 제공 또는 알선",
        "법정 부분조사 미포함 부분", "경제질서 교란 탈루혐의 일제조사",
        "타 기관 직무상 제공자료 처리", "국세환급금 결정 확인조사",
        "명백한 조세범칙 자료", "없음",
    ] | None = Field(None, description="같은 세목·기간의 해당 재조사 범위 전체에 적용되는 예외. 없음은 모든 예외를 확인한 경우")
    no_offense_resolution: StrictBool | None = Field(
        None, description="같은 자료에 대해 조세범칙조사심의위원회가 혐의 없음으로 의결했는지"
    )


class AuditFacts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    audit_periods: list[AuditPeriod] | None = Field(None, description="이번 조사 대상의 법정 과세기간. 여러 기간은 세목별·기간별로 개별 입력")
    prior_audits: list[PriorAudit] | None = Field(None, description="동일 납세자의 확인된 전체 이전 세무조사. 법정 과세기간별로 개별 입력. 조사 이력이 없으면 []")
    audit_start: date | None = Field(None, description="사전통지에 대응하는 조사 개시일")
    advance_notice: date | Literal["없음"] | None = Field(None, description="사전통지일. 통지 생략이 확인되면 없음")
    advance_notice_document: StrictBool | None = Field(None, description="시행령 제63조의6제1항 사항을 적은 문서를 납세자 또는 납세관리인에게 통지했는지")
    ordered_reaudit: StrictBool | None = Field(None, description="법 제81조의7제1항에 열거된 재조사 결정에 따른 재조사인지")
    omission_necessary: StrictBool | None = Field(None, description="사전통지하면 증거인멸 등으로 조사 목적을 달성할 수 없다고 인정되는지")
    opening_notice: StrictBool | None = Field(None, description="개시 시 법 제81조의7제6항제1호 사항을 포함한 통지서를 교부했는지")
    opening_notice_exception: StrictBool | None = Field(None, description="폐업·국내 주소/거소 및 납세관리인 없음·수령 거부/회피 중 해당하는지")
    delay_reason: Literal[
        "천재지변", "천재지변 상당 피해", "현저한 사업 손실 또는 부도·도산 우려",
        "화재 등 재해로 심각한 사업상 어려움", "시행령 제63조의7제1항제2호 해당",
        "권한 있는 기관의 장부·증거서류 압수·영치", "시행령 각 호에 준하는 사유", "없음",
    ] | None = None
    audit_difficult: StrictBool | None = Field(None, description="연기 사유 때문에 조사를 받기 곤란한지")
    delay_document: StrictBool | None = Field(None, description="시행령 제63조의7제2항 사항을 적은 연기신청 문서를 관할 세무관서의 장에게 제출했는지")
    max_revenue_or_transfer_value: Count | None = Field(None, description="조사대상 과세기간 중 최대 연간 수입금액 또는 양도가액(원)")
    initial_days: PositiveCount | None = Field(None, description="최초 조사기간 일수. 법 제81조의8제4항에 따른 중지일 제외")
    minimum_duration: StrictBool | None = Field(None, description="세목·업종·규모·난이도 등을 고려해 조사기간이 최소한인지")
    duration_limit_exception: StrictBool | None = Field(None, description="법 제81조의8제3항 단서 제1~5호 중 기간 상한 예외에 해당하는지")
    extension_number: Count | None = Field(None, description="심사할 연장 회차. 최초 1, 두 번째 2, 최초 조사기간만 검토하면 0")
    extension_days: PositiveCount | None = Field(None, description="해당 회차의 연장 일수. 법 제81조의8제4항에 따른 중지일 제외")
    extension_reason: Literal[
        "명백한 조사 기피", "거래처 조사 또는 법정 현지확인 필요",
        "탈루 혐의 포착 또는 범칙조사 개시", "천재지변·노동쟁의로 중단",
        "납세자보호관등이 탈루혐의 추가 확인 필요 인정",
        "해명 등을 위한 대상자 신청을 납세자보호관등이 인정", "없음",
    ] | None = None
    extension_approver: Literal["관할", "관할 상급", "없음"] | None = Field(
        None, description="연장을 승인한 세무관서의 장"
    )
    extension_written_notice: StrictBool | None = Field(None, description="연장 사유와 기간을 납세자에게 문서로 통지했는지")
    expansion_during_audit: StrictBool | None = Field(None, description="조사 진행 중 범위를 확대하는지")
    expansion_reason: Literal["다른 기간·세목·항목의 구체적 탈루 증거", "다른 기간의 동일 항목에 동일·유사 혐의 또는 착오 의심", "없음"] | None = None
    expansion_investigation_needed: StrictBool | None = Field(None, description="시행령 제63조의10 각 호 사유로 확대 대상 조사가 필요한지")
    expansion_written_notice: StrictBool | None = Field(None, description="확대 사유와 범위를 납세자에게 문서로 통지했는지")
    audit_end: date | None = Field(None, description="조사를 마친 날")
    result_notice: date | Literal["없음"] | None = Field(None, description="납세자에게 서면으로 결과를 통지한 날. 미통지 확인 시 없음")
    public_service_case: StrictBool | None = Field(None, description="법 제11조제1항 각 호 중 하나에 해당하는지")
    result_exception: StrictBool | None = Field(None, description="시행령 제63조의13제2항의 결과통지 예외 중 하나에 해당하는지")
    result_stage: Literal["전체", "일부", "나머지"] | None = Field(None, description="통지 대상을 구분. 제81조의12제2항의 통지불능 부분을 제외하면 일부, 사유 해소 후 유보 부분이면 나머지")
    partial_grounds: StrictBool | None = Field(None, description="법 제81조의12제2항 각 호 사유로 기한 내 통지할 수 없는 부분이 있었는지")
    taxpayer_consented: StrictBool | None = Field(None, description="납세자가 일부 결과통지에 동의했는지")
    partial_reason_end: date | None = Field(None, description="일부 결과를 통지할 수 없던 사유가 해소된 날")
    result_deadline_nonbusiness_days: list[date] | None = Field(
        None, description="계산한 기본 만료일부터 연속하는 제5조제1항의 공휴일·대체공휴일·노동절 날짜. 해당 날짜가 없다고 확인하면 []; 토·일은 자동 반영"
    )


_FIRST_NOTICE = date(2024, 1, 1)
_NOTICE_CHANGE = date(2025, 1, 1)
_ALL_ISSUES = date(2026, 7, 1)
_DELAY_CHANGE = date(2026, 8, 11)
_OCTOBER = date(2026, 10, 2)
_JANUARY_2027 = date(2027, 1, 1)
_APRIL_2027 = date(2027, 4, 1)          # 제11조(공시송달) 개정 시행 — 부칙 제2조: 시행 이후 공시송달하는 경우부터
_JUNE_2027 = date(2027, 6, 23)          # 제83조의2 신설 시행 — 이 도구가 쓰지 않는 조문
_LAST_VERIFIED = date(2026, 12, 21)


def _verdict(ok, reason, *missing, **details):
    return {
        "판정": {True: "요건 충족", False: "요건 불충족", None: "판단 불가"}[ok],
        "사유": reason,
        "추가 필요 사실": list(missing),
        **details,
    }


def _conditions(*conditions):
    failures = [label for value, label in conditions if value is False]
    if failures:
        return _verdict(False, "미충족 요건: " + ", ".join(failures))
    missing = [label for value, label in conditions if value is None]
    if missing:
        return _verdict(None, "요건 확인에 필요한 사실이 부족합니다.", *missing)
    return _verdict(True, "입력 사실이 검토 대상 요건을 충족합니다.")


def _repeat(facts, _):
    if facts.prior_audits == []:
        return _verdict(True, "이전 세무조사가 없어 중복조사 금지에 저촉되지 않습니다.")
    if not facts.audit_periods or facts.prior_audits is None:
        return _verdict(None, "세목과 과세기간을 대조할 수 없습니다.", "현재 조사와 이전 조사 전체의 세목별 과세기간")
    checks = []
    for prior in facts.prior_audits:
        overlapping = [
            current for current in facts.audit_periods
            if prior.tax == current.tax and prior.start <= current.end and current.start <= prior.end
        ]
        if not overlapping:
            continue
        match = any((prior.start, prior.end) == (current.start, current.end) for current in overlapping)
        if not match:
            checks.append((None, f"{prior.tax} {prior.start}~{prior.end}과 겹치는 법정 과세기간의 일치 여부"))
            continue
        confirmed = None if prior.exception is None else prior.exception != "없음"
        if prior.exception == "명백한 조세범칙 자료":
            confirmed = _negate(prior.no_offense_resolution)
        checks.append((confirmed, f"{prior.tax} {prior.start}~{prior.end}의 재조사 예외와 적용 범위"))
    if not checks:
        return _verdict(True, "같은 세목에서 겹치는 조사대상 과세기간이 없습니다.")
    return _conditions(*checks)


def _negate(value):
    return None if value is None else not value


def _notice(facts, day):
    audit_start, notice = facts.audit_start, facts.advance_notice
    if notice == "없음":
        if facts.omission_necessary is not True:
            return _conditions((facts.omission_necessary, "사전통지 시 조사 목적 달성 불가 인정"))
        if facts.opening_notice is True or facts.opening_notice_exception is True:
            return _verdict(True, "사전통지 생략 사유와 개시통지서 교부 또는 교부 예외가 확인됩니다.")
        return _conditions(
            (facts.opening_notice if facts.opening_notice_exception is False else None,
             "적법한 개시통지서 교부 또는 제63조의6제2항의 교부 예외")
        )
    if notice is None or audit_start is None:
        return _verdict(None, "사전통지 기한을 계산할 수 없습니다.", "사전통지일 또는 생략 여부", "조사 개시일")
    if notice < _FIRST_NOTICE:
        return _verdict(None, "원문 확인 필요", "사전통지일에 시행 중인 조문 및 부칙")
    if notice > day:
        return _verdict(None, "기준일 이후의 통지일입니다.", "통지일 또는 기준일")
    days = (audit_start - notice).days
    if notice < _NOTICE_CHANGE:
        required = 15
    elif facts.ordered_reaudit is not None:
        required = 7 if facts.ordered_reaudit else 20
    else:
        deadline_met = None if 7 <= days < 20 else days >= 20
        return _conditions(
            (deadline_met, "사전통지 기한 판정을 위한 법 제81조의7제1항의 재조사 결정 여부"),
            (facts.advance_notice_document, "법정 사항을 기재한 사전통지 문서"),
        ) | {"통지 간격(일)": days, "법정 통지 간격(일)": [7, 20]}
    return _conditions(
        (days >= required, "사전통지 기한"),
        (facts.advance_notice_document, "법정 사항을 기재한 사전통지 문서"),
    ) | {"통지 간격(일)": days, "법정 통지 간격(일)": required}


def _delay(facts, day):
    received = None if facts.advance_notice is None else facts.advance_notice != "없음"
    reason = facts.delay_reason
    if reason == "천재지변" and day >= _DELAY_CHANGE:
        qualifying = None
    elif reason == "현저한 사업 손실 또는 부도·도산 우려" and day < _DELAY_CHANGE:
        qualifying = None  # 시행령 제63조의7제1항제4호에 준하는지 별도 확인
    else:
        qualifying = None if reason is None else reason != "없음"
    return _conditions(
        (received, "사전통지 수령 여부"),
        (qualifying, "해당 시행본의 연기 사유(개정 후 천재지변은 상당 피해 여부 포함)"),
        (facts.audit_difficult, "해당 사유로 조사받기 곤란"),
        (facts.delay_document, "관할 세무관서의 장에 대한 연기신청 문서 제출"),
    )


def _duration(facts, _):
    value = facts.max_revenue_or_transfer_value
    if value is None:
        capped = None if facts.duration_limit_exception is not True else False
    elif value >= 10_000_000_000 or facts.duration_limit_exception is True:
        capped = False
    else:
        capped = None if facts.duration_limit_exception is None else True
    initial_within_cap = None if facts.initial_days is None else facts.initial_days <= 20
    checks = [(facts.minimum_duration, "세목·업종·규모·난이도 등을 고려한 최소 조사기간")]
    if capped is True:
        checks.append((initial_within_cap, "최초 조사기간 20일 이내(중지일 제외)"))
    elif capped is None and initial_within_cap is not True:
        checks.append((None, "최대 연간 수입금액·양도가액, 기간 상한 예외 및 최초 조사기간"))

    if facts.extension_number is None:
        checks.append((None, "연장 회차(최초 조사기간만 검토 시 0)"))
    elif facts.extension_number > 0:
        reason = facts.extension_reason
        checks.extend([
            (None if reason is None else reason != "없음", "제81조의8제1항 단서의 연장 사유"),
            (facts.extension_written_notice, "연장 사유와 기간의 문서 통지"),
        ])
        if capped is not False:
            # 제3항 단서는 기간 상한을 제외한다. 승인 여부는 제2항에 따라
            # 기간을 정한 조사인지에 따라 따로 처리한다.
            days_ok = None if facts.extension_days is None else facts.extension_days <= 20
            if capped is True or days_ok is not True:
                checks.append((days_ok if capped else None, "연장기간 20일 이내와 상한 예외"))
        if value is None:
            checks.append((None, "제2항 적용 판단에 필요한 최대 연간 수입금액 또는 양도가액"))
        elif value < 10_000_000_000:
            needed = "관할" if facts.extension_number == 1 else "관할 상급"
            approval = facts.extension_approver
            checks.append((None if approval is None else approval == needed, f"{needed} 세무관서의 장의 승인"))
    return _conditions(*checks)


def _scope(facts, _):
    if facts.expansion_during_audit is False:
        return _verdict(None, "조사진행 중 범위확대를 판단하는 조문입니다.", "조사 진행 중 변경인지 확인")
    reason = facts.expansion_reason
    return _conditions(
        (facts.expansion_during_audit, "조사진행 중 범위확대 여부"),
        (None if reason is None else reason != "없음", "시행령 제63조의10 각 호의 확대 사유"),
        (facts.expansion_investigation_needed, "확대 대상에 대한 조사 필요성"),
        (facts.expansion_written_notice, "확대 사유와 범위의 문서 통지"),
    )


def _result(facts, day):
    if facts.result_exception is True:
        return _verdict(True, "시행령 제63조의13제2항의 결과통지 예외에 해당합니다.")
    if facts.result_exception is None:
        return _verdict(None, "통지 의무를 확정할 수 없습니다.", "시행령 제63조의13제2항의 예외 해당 여부")
    if facts.result_stage is None or facts.audit_end is None:
        return _verdict(None, "통지의 기산일을 확정할 수 없습니다.", "조사 종료일", "전체·일부·나머지 통지 중 해당 구분")
    start = facts.audit_end
    if facts.result_stage != "전체":
        eligibility = _conditions(
            (facts.partial_grounds, "법 제81조의12제2항 각 호에 따른 기한 내 통지불능"),
            (facts.taxpayer_consented, "납세자의 일부 결과통지 동의"),
        )
        if eligibility["판정"] != "요건 충족":
            return eligibility
        if facts.result_stage == "나머지":
            if facts.partial_reason_end is None:
                return _verdict(None, "나머지 통지의 기산일을 확정할 수 없습니다.", "통지불능 사유 해소일")
            if facts.partial_reason_end < start:
                return _verdict(None, "통지불능 사유 해소일이 조사 종료일보다 앞섭니다.", "기산일 재확인")
            start = facts.partial_reason_end
    notice = facts.result_notice
    if start > day or notice is None or (isinstance(notice, date) and not start <= notice <= day):
        return _verdict(None, "기산일과 실제 통지 여부 또는 통지일을 확인해야 합니다.", "기산일과 기준일까지의 서면 통지 여부·통지일")

    if facts.public_service_case is None:
        return _verdict(None, "20일과 40일 중 적용기간을 확정할 수 없습니다.", "제11조제1항 각 호 해당 여부")
    allowance = 40 if facts.public_service_case else 20
    deadline = start + timedelta(days=allowance)
    holidays = facts.result_deadline_nonbusiness_days
    # 쉬는 날은 다른 기한 도구와 같은 달력(국세기본법 제5조제1항 — 토·일요일, 공휴일·대체공휴일, 노동절)에 입력한 날을 더해 읽는다
    deadline, _skipped, outside = roll_deadline(deadline, True, holidays or ())
    details = {"기간(일)": allowance, "기산 사건일": start.isoformat()}
    if isinstance(notice, date) and notice <= deadline:
        return _verdict(True, "결과 서면통지를 기한 내에 했습니다.", **details)
    if notice == "없음" and day <= deadline:
        return _verdict(None, "기준일에 통지 기한이 지나지 않았습니다.", "기한 내 서면통지 여부", **details)
    if holidays is None:
        return _verdict(None, "공휴일 등에 따른 만료일 이월을 확인해야 합니다.", "기본 만료일부터 연속하는 법정 휴일(없으면 빈 목록)", **details)
    # 공휴일표 밖의 해는 설·추석 등을 알 수 없다 — 입력한 휴일도 없고 기한 뒤 7일 안이면 지났다고 단정하지 않는다
    seen = notice if isinstance(notice, date) else day
    if outside and not holidays and seen <= deadline + timedelta(days=7):
        return _verdict(None, "통지 기한의 말일이 공휴일표 밖의 해에 있어 설·추석 연휴나 임시공휴일로 기한이 넘어가는지 확인하지 못했습니다.",
                        "기본 만료일부터 연속하는 법정 휴일(확인해 result_deadline_nonbusiness_days에 입력)", **details)
    return _verdict(False, "결과 서면통지 기한이 지났습니다.", **details, 통지기한=deadline.isoformat())


_CHECKS = {
    "중복조사": _repeat, "사전통지": _notice, "연기": _delay,
    "기간연장": _duration, "범위확대": _scope, "결과통지": _result,
}


def _citation(text, day, decree=False, in_force=True):
    if decree:
        sequence, effective = (248239, "20230401") if day < _ALL_ISSUES else (283623, "20260701")
    elif day < _NOTICE_CHANGE:
        sequence, effective = 257977, "20240101"
    elif day < _ALL_ISSUES:
        sequence, effective = 267577, "20250101"
    elif day < _DELAY_CHANGE:
        sequence, effective = 286425, "20260602"
    elif day < _OCTOBER:
        sequence, effective = 288571, "20260811"
    elif day < _JANUARY_2027:
        sequence, effective = 289999, "20261002"
    else:
        # 법률 제22143호 시행본. 이 도구가 싣는 조문 원문은 2026-10-02 시행본과 같다(2026-12-24 조 단위 대조). 2027-04-01부터 제11조만 바뀐다(2026-12-25 대조).
        sequence, effective = 292967, "20270101" if day < _APRIL_2027 else "20270401" if day < _JUNE_2027 else "20270623"
    title = text.split("(", 1)[0]
    number, _, branch = title.removeprefix("제").partition("조")
    anchor = f"J{number}:{branch.removeprefix('의') or '0'}"
    return {
        "법령": "국세기본법 시행령" if decree else "국세기본법",
        "시행일": f"{effective[:4]}-{effective[4:6]}-{effective[6:]}",
        "조문": title, "원문": text, "기준일 시행 중": in_force,
        "링크": (
            "https://www.law.go.kr/LSW/lsInfoR.do?ancYnChk=0&chrClsCd=010202"
            f"&efYd={effective}&lsiSeq={sequence}#{anchor}"
        ),
    }


def _notice_paragraphs(text):
    return "\n".join(
        line for line in text.splitlines()
        if line.startswith(("제81조의7", "⑥", "1. 제1항 단서", "2. 제4항제2호"))
    )


def _citations(issue, facts, day):
    public_service = source.LAW_PUBLIC_SERVICE if day < _APRIL_2027 else source.LAW_PUBLIC_SERVICE_APRIL
    notice_text = source.LAW_NOTICE if day >= _DELAY_CHANGE else source.LAW_NOTICE_JUNE
    if issue == "사전통지":
        applicable_text = source.LAW_NOTICE_OLD if day < _NOTICE_CHANGE else notice_text
        citations = [
            _citation(_notice_paragraphs(applicable_text), day),
            _citation(source.DECREE_NOTICE, day, decree=True),
        ]
        if isinstance(facts.advance_notice, date) and _FIRST_NOTICE <= facts.advance_notice < _NOTICE_CHANGE <= day:
            citations.append(_citation(_notice_paragraphs(source.LAW_NOTICE_OLD), facts.advance_notice, in_force=False))
        if day >= _NOTICE_CHANGE:
            citations.append({
                "법령": "국세기본법", "조문": "법률 제20611호 부칙 제8조",
                "원문": "제81조의7제1항 본문의 개정규정은 이 법 시행 이후 세무조사를 사전통지하는 경우부터 적용한다.",
                "기준일 시행 중": True,
                "링크": "https://www.law.go.kr/LSW/lsRvsDocListP.do?chrClsCd=010202&lsId=001586&lsRvsGubun=all",
            })
        return citations
    laws, decrees = {
        "중복조사": ([source.LAW_REPEAT], [source.DECREE_REPEAT]),
        "연기": ([notice_text], [source.DECREE_DELAY]),
        "기간연장": ([source.LAW_DURATION], [source.DECREE_STOP]),
        "범위확대": ([source.LAW_SCOPE], [source.DECREE_SCOPE]),
        "결과통지": ([source.LAW_RESULTS, source.LAW_PERIOD, source.LAW_DEADLINE, public_service],
                 [source.DECREE_RESULTS, source.DECREE_PUBLIC_SERVICE]),
    }[issue]
    citations = [_citation(text, day) for text in laws] + [_citation(text, day, decree=True) for text in decrees]
    if issue == "결과통지" and day >= _APRIL_2027:
        citations.append({
            "법령": "국세기본법", "조문": "법률 제22143호 부칙 제2조",
            "원문": "제11조의 개정규정은 같은 개정규정 시행 이후 공시송달하는 경우부터 적용한다.",
            "기준일 시행 중": True,
            "링크": "https://www.law.go.kr/LSW/lsRvsDocListP.do?chrClsCd=010202&lsId=001586&lsRvsGubun=all",
        })
    return citations


# 판정 계산에 넣지 않은 요건 — 조문 원문(2026.10.2. 시행본 국세기본법 제12조·제81조의4·제81조의7·제81조의8·제81조의11·제81조의12)에 있는 것
ALSO_CHECK = {
    "중복조사": [
        "이전 조사에는 조세범 처벌절차법에 따른 조세범칙조사도 들어갑니다(국세기본법 제81조의4제1항 괄호) — 범칙조사 이력을 빼고 넣으면 재조사가 아닌 것으로 판정됩니다.",
        "제81조의11제3항제3호부터 제6호까지의 사유로 하는 부분조사는 같은 세목·같은 과세기간에 2회를 넘겨 할 수 없습니다(제81조의11제4항) — 이 도구는 부분조사 횟수를 세지 않습니다.",
    ],
    "사전통지": [
        "통지일은 통지서가 납세자에게 도달한 날입니다. 전자송달은 지정한 전자우편주소에 입력된 때(국세정보통신망 저장이면 저장된 때)입니다(국세기본법 제12조제1항) — 발송일을 넣으면 기간이 길게 계산됩니다.",
        "제81조의7제1항 단서에 따라 사전통지를 하지 않고 조사를 시작하면 사전통지 사항과 통지하지 않은 사유 등이 담긴 세무조사통지서를 교부해야 합니다(제81조의7제6항제1호, 폐업 등 대통령령으로 정하는 경우 제외).",
    ],
    "연기": [
        "연기신청을 받은 관할 세무관서의 장은 승인 여부(연기 결정이면 연기한 기간 포함)를 조사 개시 전까지 통지해야 합니다(국세기본법 제81조의7제3항).",
        "연기 사유가 소멸했거나 조세채권 확보를 위해 긴급히 개시할 필요가 있으면 연기한 기간이 끝나기 전에도 조사를 개시할 수 있습니다(제4항). "
        "사유 소멸로 개시하려면 개시 5일 전까지 그 사실과 조사기간을 통지해야 하고(제5항), 긴급 개시이면 그 사유가 적힌 세무조사통지서를 교부해야 합니다(제6항제2호 — 폐업 등 대통령령으로 정하는 경우는 예외, 제6항 단서).",
    ],
    "기간연장": [
        "조사 중지는 납세자가 자료의 제출을 지연하는 등 대통령령으로 정하는 사유로 세무조사를 진행하기 어려운 경우에 할 수 있고, 그 중지기간은 세무조사 기간과 연장기간에 산입하지 않습니다(국세기본법 제81조의8제4항) — 입력한 중지일수가 법정 사유에 따른 것인지 확인하세요.",
        "기간을 연장하면 그 사유와 기간을, 조사를 중지·재개하면 그 사유를 문서로 통지해야 합니다(제81조의8제7항).",
    ],
    "범위확대": [],
    "결과통지": [
        "조사결과는 서면 통지와 함께 납세자에게 설명해야 하고, 세무조사 내용·결정 또는 경정할 과세표준과 세액 및 산출근거 등이 들어가야 합니다(국세기본법 제81조의12제1항 각 호) — 이 도구는 통지 날짜만 봅니다.",
        "통지일은 통지서가 도달한 날입니다(제12조제1항, 전자송달은 입력·저장된 때).",
    ],
}


def check(issues: list[Issue], facts: AuditFacts, as_of: date, rechecked: tuple[date, date] | None = None) -> dict:
    """rechecked: (시작일, 끝일) — 시작일 뒤 끝일까지 법령 연혁에 새 시행본이 없음을 확인한 구간."""
    last_verified = _LAST_VERIFIED
    if rechecked and rechecked[0] <= _LAST_VERIFIED < rechecked[1]:
        last_verified = rechecked[1]
    rows = []
    for issue in dict.fromkeys(issues):
        first = _FIRST_NOTICE if issue == "사전통지" else _ALL_ISSUES
        supported = first <= as_of <= last_verified
        if supported:
            citations = _citations(issue, facts, as_of)
            result = _CHECKS[issue](facts, as_of)
        elif as_of > last_verified:
            citations = []
            result = _verdict(None, "확인 기준일 이후의 개정 및 부칙 적용 여부를 확인하지 못했습니다.",
                              "기준일에 시행 중인 법률·시행령 원문 및 부칙")
        else:
            citations = []
            result = _verdict(None, "원문 확인 필요", "기준일에 시행 중인 법률·시행령 원문 및 부칙")
        rows.append({
            "쟁점": issue, "기준일 시행 원문 확인": supported, "근거": citations, **result,
        })
        if supported:
            rows[-1]["함께 확인"] = ALSO_CHECK[issue]
    response = {"기준일": as_of.isoformat(), "확인 기준일": _LAST_VERIFIED.isoformat(), "판정": rows}
    if as_of > last_verified:
        response["다시 조회"] = (
            "국가법령정보센터에서 국세기본법과 같은 법 시행령의 연혁을 열고, "
            f"{as_of} 시행본의 해당 쟁점 조문과 부칙의 적용례를 확인하세요."
        )
    return response
