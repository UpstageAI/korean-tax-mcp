"""법인 거주지 안내의 사업연도별 조문과 외국법인 기준. 구간은 시작일 포함, 끝일 제외."""
from dataclasses import dataclass
from datetime import date

from .effective_dates import EffectiveRow

YEAR_MIN, YEAR_MAX = 2016, 2026
FIRST_YEAR = date(YEAR_MIN, 1, 1)
END = date(YEAR_MAX + 1, 1, 1)
FISCAL_YEAR = "판정하려는 사업연도(year)"
RENUMBERED = date(2019, 1, 1)
REPEALED = date(2020, 1, 1)
AFTER_REPEAL_YEAR = date(REPEALED.year + 1, 1, 1)


def _dotted(day: date) -> str:
    return f"{day.year}.{day.month}.{day.day}."


@dataclass(frozen=True)
class ResidenceArticles:
    definition: str
    decree: str
    domestic_scope: str
    foreign_scope: str
    exempt: str
    withholder: str

    @property
    def domestic(self) -> str:
        return f"{self.definition}제1호"

    @property
    def foreign(self) -> str:
        return f"{self.definition}제3호"


_OLD = ResidenceArticles(
    definition="법인세법 제1조", decree="법인세법 시행령 제1조제2항",
    domestic_scope="법인세법 제2조제1항제1호, 제3조제1항·제3항",
    foreign_scope="법인세법 제2조제1항제2호, 제3조제1항·제4항",
    exempt="법인세법 제2조제3항", withholder="법인세법 제2조제5항",
)
_NEW = ResidenceArticles(
    definition="법인세법 제2조", decree="법인세법 시행령 제2조제2항",
    domestic_scope="법인세법 제3조제1항제1호, 제4조제1항·제3항",
    foreign_scope="법인세법 제3조제1항제2호, 제4조제4항·제5항",
    exempt="법인세법 제3조제2항", withholder="법인세법 제3조제4항",
)
_REFORM = f"{_dotted(RENUMBERED)} 시행 전부개정"
RESIDENCE_ARTICLES = (
    EffectiveRow(FIRST_YEAR, RENUMBERED, _OLD,
                 f"{_OLD.definition}제1호·제3호, 법인세법 제2조·제3조, {_OLD.decree}", FISCAL_YEAR),
    EffectiveRow(RENUMBERED, END, _NEW,
                 f"{_NEW.definition}제1호·제3호, 법인세법 제3조·제4조, {_NEW.decree}", FISCAL_YEAR),
)


@dataclass(frozen=True)
class ThirdCriterion:
    applies: bool
    description: str
    # 제3호만 입력한 경우, 삭제 시행연도에 걸치는 사업연도에 덧붙이는 안내
    fiscal_year_note: str = ""


INDEPENDENT_ENTITY = "독립한 권리·의무 주체"
_THIRD_TEXT = "제3호 구성원과 독립하여 자산을 소유하거나 소송의 당사자가 되는 등 직접 권리·의무의 주체가 되는 단체, "
_DECREE = "대통령령 제29529호"
_COMMENCEMENT = f"{_DECREE} 부칙 제1조 단서"
_REGISTRATION = f"{_DECREE} 부칙 제14조"
_REPEAL_DATE = _dotted(REPEALED)
_REPEAL_EFFECT = f"{_REPEAL_DATE} 시행({_COMMENCEMENT})"
_AMENDMENT = "2019.2.12. 개정으로 삭제"
DELETION = f"{_AMENDMENT}, {_REPEAL_EFFECT}"
_DELETED_TEXT = f"(제3호 '{INDEPENDENT_ENTITY}'는 {DELETION}) "
_BEFORE_NOTE = (f"제3호만으로 충족 — 제3호는 {DELETION}이라 사업연도가 {REPEALED.year}년에 걸치면"
                "(역년과 다른 사업연도) 그 사업연도에 제3호를 쓸 수 있는지 확인")
_AFTER_NOTE = (f"사업연도가 {REPEALED.year - 1}년에 시작해 {REPEALED.year}년에 걸치면(역년과 다른 사업연도) "
               f"그 사업연도에 삭제 전 제3호를 쓸 수 있는지 확인 — 삭제는 {_REPEAL_EFFECT}")
REGISTRATION_NOTE = (f"{_REPEAL_DATE} 전에 국내사업장 설치신고·사업자등록을 한 외국단체가 제3호 삭제로 외국법인이 아니게 되면 "
                     f"소득세법 제168조에 따른 사업자등록을 다시 해야 함({_REGISTRATION})")
_POST_REPEAL_BASIS = f"{_COMMENCEMENT}, {_REGISTRATION}"
THIRD_CRITERION = (
    EffectiveRow(FIRST_YEAR, RENUMBERED, ThirdCriterion(True, _THIRD_TEXT),
                 f"{_OLD.decree}제3호", FISCAL_YEAR),
    EffectiveRow(RENUMBERED, REPEALED, ThirdCriterion(True, _THIRD_TEXT, _BEFORE_NOTE),
                 f"{_NEW.decree}제3호", FISCAL_YEAR, _COMMENCEMENT),
    EffectiveRow(REPEALED, AFTER_REPEAL_YEAR, ThirdCriterion(False, _DELETED_TEXT, _AFTER_NOTE),
                 _NEW.decree, FISCAL_YEAR, _POST_REPEAL_BASIS),
    EffectiveRow(AFTER_REPEAL_YEAR, END, ThirdCriterion(False, _DELETED_TEXT),
                 _NEW.decree, FISCAL_YEAR, _POST_REPEAL_BASIS),
)

# 연도를 생략한 개요와 모든 연도에 공통인 안내도 같은 조문·시행일을 쓴다.
APPLICATION = (f"year는 판정하려는 사업연도 — {RENUMBERED.year - 1}년까지는 {_OLD.definition}, "
               f"{RENUMBERED.year}년부터는 {_NEW.definition.removeprefix('법인세법 ')}({_REFORM}으로 조 번호 이동). "
               "지난 사업연도는 그 사업연도에 시행 중이던 조문으로 본다")
YEAR_CHANGES = (
    f"{RENUMBERED.year - 1}년까지: 정의는 {_OLD.definition}, 외국법인 기준은 {_OLD.decree.removeprefix('법인세법 ')} 제1호~제4호",
    f"{RENUMBERED.year}년부터: 정의는 {_NEW.definition}({_REFORM} — 내국법인·외국법인의 뜻은 같고 조 번호만 이동), "
    f"외국법인 기준은 {_NEW.decree.removeprefix('법인세법 ')}(제3호는 {_AMENDMENT}, {_REPEAL_DATE} 시행 — {REPEALED.year - 1}년까지는 제3호 있음)",
)
THIRD_LIMIT = (f"시행령 제3호({INDEPENDENT_ENTITY}) 삭제는 {_REPEAL_EFFECT} — {REPEALED.year - 1}년까지는 제3호를 기준으로 쓰고, "
               f"사업연도가 {REPEALED.year}년에 걸치면 확인 필요로 안내한다")
