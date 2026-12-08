import re
from collections import Counter
from datetime import date
from decimal import Decimal
from fractions import Fraction
from typing import Literal

Kind = Literal["cardinal", "ordinal", "fraction", "percent", "minutes", "date"]

RUSSIAN = {
    "ноль": 0,
    "один": 1,
    "одна": 1,
    "одно": 1,
    "два": 2,
    "две": 2,
    "двух": 2,
    "оба": 2,
    "обе": 2,
    "обоих": 2,
    "три": 3,
    "трех": 3,
    "трёх": 3,
    "четыре": 4,
    "четырех": 4,
    "четырёх": 4,
    "пять": 5,
    "пяти": 5,
    "шесть": 6,
    "шести": 6,
    "семь": 7,
    "семи": 7,
    "восемь": 8,
    "восьми": 8,
    "девять": 9,
    "девяти": 9,
    "десять": 10,
    "десяти": 10,
    **dict(
        zip(
            "одиннадцать двенадцать тринадцать четырнадцать пятнадцать шестнадцать "
            "семнадцать восемнадцать девятнадцать".split(),
            range(11, 20),
            strict=True,
        )
    ),
    "двадцать": 20,
    "двадцати": 20,
    "тридцать": 30,
    "тридцати": 30,
    "сорок": 40,
    "сорока": 40,
    "пятьдесят": 50,
    "шестьдесят": 60,
    "семьдесят": 70,
    "восемьдесят": 80,
    "девяносто": 90,
    "сто": 100,
    "двести": 200,
    "триста": 300,
    "четыреста": 400,
    "пятьсот": 500,
    "шестьсот": 600,
    "семьсот": 700,
    "восемьсот": 800,
    "девятьсот": 900,
    "тысяча": 1000,
    "тысячи": 1000,
    "тысяч": 1000,
    "миллион": 10**6,
    "миллиона": 10**6,
    "миллионов": 10**6,
    "миллиард": 10**9,
    "миллиарда": 10**9,
    "миллиардов": 10**9,
}
FRENCH = {
    **dict(
        zip(
            "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize "
            "quatorze quinze seize".split(),
            range(17),
            strict=True,
        )
    ),
    "une": 1,
    "vingt": 20,
    "vingts": 20,
    "trente": 30,
    "quarante": 40,
    "cinquante": 50,
    "soixante": 60,
    "cent": 100,
    "cents": 100,
    "mille": 1000,
    "million": 10**6,
    "millions": 10**6,
    "milliard": 10**9,
    "milliards": 10**9,
}
ORDINAL_RU = ("перв втор трет четверт пят шест седьм восьм девят десят").split()
ORDINAL_FR = (
    "premier deuxième troisième quatrième cinquième sixième septième huitième neuvième dixième"
).split()
TOKEN = re.compile(
    r"(?<!\w)\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[,.]\d+)?"
    r"|\d+/\d+|\d+(?:[,.]\d+)?|[^\W\d_]+|%|[^\s]",
)
NUMBER_SUFFIX = {"er", "re", "e", "ème", "й", "я", "ый", "ое", "ую"}
RU_PERCENT = {"процент", "процента", "процентов", "процентам", "процентах", "процентами"}
FRACTIONS = {
    "полтора": Fraction(3, 2),
    "полторы": Fraction(3, 2),
    "половина": Fraction(1, 2),
    "половину": Fraction(1, 2),
    "moitié": Fraction(1, 2),
}
DENOMINATORS = {
    "demi": 2,
    "demie": 2,
    "tiers": 3,
    "quart": 4,
    "quarts": 4,
    "треть": 3,
    "трети": 3,
    "третей": 3,
    "четверть": 4,
    "четверти": 4,
}
MINUTE_UNITS = {
    "minute": 1,
    "minutes": 1,
    "минута": 1,
    "минуты": 1,
    "минут": 1,
    "heure": 60,
    "heures": 60,
    "час": 60,
    "часа": 60,
    "часов": 60,
}
HALF_HOUR = {"полчаса", "получаса"}
APPROXIMATE = {"dizaine": 10, "vingtaine": 20, "trentaine": 30}
MONTHS_RU = (
    "января февраля марта апреля мая июня июля августа сентября октября ноября декабря"
).split()
MONTHS_FR = (
    "janvier février mars avril mai juin juillet août septembre octobre novembre décembre"
).split()
MONTHS = {name: index for names in (MONTHS_RU, MONTHS_FR) for index, name in enumerate(names, 1)}
NAMED_DATE = re.compile(
    rf"(?<!\w)([0-9]{{1,2}})(?:er)?\s+({'|'.join(MONTHS)})(?:\s+([0-9]{{4}}))?(?!\w)"
)
PRINTED_DATE = re.compile(
    r"(?<!\w)(?:([0-9]{4})[-/]([0-9]{1,2})[-/]([0-9]{1,2})"
    r"|([0-9]{1,2})[./]([0-9]{1,2})[./]([0-9]{4}))(?!\w)"
)
RU_ORDINAL_ENDINGS = {
    "ый",
    "ой",
    "ий",
    "ая",
    "яя",
    "ое",
    "ее",
    "ые",
    "ие",
    "ого",
    "его",
    "ому",
    "ему",
    "ым",
    "им",
    "ом",
    "ем",
    "ьем",
    "ью",
    "ую",
    "юю",
    "ых",
    "их",
}


def word_value(tokens: list[str], french: bool) -> int:
    vocab = FRENCH if french else RUSSIAN
    values = [vocab[token] for token in tokens]
    if french:
        # quatre-vingt(s), including compositions such as quatre-vingt-dix.
        values = [
            80 if value == 4 and values[index + 1 : index + 2] == [20] else value
            for index, value in enumerate(values)
            if value != 20 or index == 0 or values[index - 1] != 4
        ]
    total = current = 0
    for value in values:
        if value >= 1_000:
            total += (current or 1) * value
            current = 0
        elif value == 100 and french:
            current = (current or 1) * 100
        else:
            current += value
    return total + current


def quantities(text: str, *, french: bool) -> Counter[tuple[Kind, Fraction]]:
    vocabulary = FRENCH if french else RUSSIAN
    output: Counter[tuple[Kind, Fraction]] = Counter()

    def consume_date(found: re.Match[str]) -> str:
        if found.re is NAMED_DATE:
            day, month, year = int(found[1]), MONTHS[found[2]], int(found[3] or 0)
        else:
            year, month, day = map(
                int, found.groups()[:3] if found[1] else found.groups()[3:][::-1]
            )
        try:
            date(year or 2000, month, day)
        except ValueError:
            return found.group()
        output[("date", Fraction(year * 10000 + month * 100 + day))] += 1
        return " " * len(found.group())

    body = NAMED_DATE.sub(consume_date, PRINTED_DATE.sub(consume_date, text.casefold()))
    tokens = list(TOKEN.finditer(body))
    i = 0
    while i < len(tokens):
        token = tokens[i].group()
        end = i + 1
        kind: Kind = "cardinal"
        value: Fraction | None = None
        if token[0].isdecimal():
            digits = re.sub(r"\s", "", token).replace(",", ".")
            if "/" in digits:
                numerator, denominator = map(int, digits.split("/"))
                if denominator:
                    value, kind = Fraction(numerator, denominator), "fraction"
            else:
                value = Fraction(Decimal(digits))
            ordinal = end
            if ordinal < len(tokens) and tokens[ordinal].group() == "-":
                ordinal += 1
            if (
                ordinal < len(tokens)
                and tokens[ordinal].group() in NUMBER_SUFFIX
                and tokens[i].end() == tokens[i + 1].start()
            ):
                end, kind = ordinal + 1, "ordinal"
        elif token in HALF_HOUR:
            value, kind = Fraction(30), "minutes"
        elif token in APPROXIMATE and french:
            value = Fraction(APPROXIMATE[token])
        elif token in FRACTIONS:
            value, kind = FRACTIONS[token], "fraction"
        elif token in vocabulary:
            words = [token]
            while end < len(tokens):
                part = tokens[end].group()
                if part in vocabulary:
                    words.append(part)
                elif not (
                    french
                    and end + 1 < len(tokens)
                    and (
                        (part in {"-", "‑"} and tokens[end + 1].group() in vocabulary)
                        or (
                            part == "et"
                            and FRENCH[words[-1]] in {20, 30, 40, 50, 60}
                            and tokens[end + 1].group() in {"un", "une", "onze"}
                        )
                    )
                ):
                    break
                end += 1
            value = Fraction(word_value(words, french))
            if len(words) == 1 and value >= 1_000 and token not in {"mille", "тысяча"}:
                # Bare plural magnitudes often express an indefinite quantity.
                value = None
        else:
            choices = ORDINAL_FR if french else ORDINAL_RU
            ordinal_word = (
                {"première": "premier", "second": "deuxième", "seconde": "deuxième"}.get(
                    token, token
                )
                if french
                else token
            )
            for index, stem in enumerate(choices):
                if (french and ordinal_word == stem) or (
                    not french
                    and ordinal_word.startswith(stem)
                    and ordinal_word[len(stem) :] in RU_ORDINAL_ENDINGS
                ):
                    value, kind = Fraction(index + 1), "ordinal"
                    break
        following = [found.group() for found in tokens[end : end + 2]]
        if value is not None and kind == "cardinal" and following and following[0] in DENOMINATORS:
            value, kind = value / DENOMINATORS[following[0]], "fraction"
            end += 1
            following = [found.group() for found in tokens[end : end + 2]]
        if value is not None and kind in {"cardinal", "fraction"} and following:
            offset = int(following[0] in {"-", "‑", "de"})
            if offset < len(following) and following[offset] in MINUTE_UNITS:
                unit = MINUTE_UNITS[following[offset]]
                value *= unit
                kind = "minutes"
                end += offset + 1
                following = [found.group() for found in tokens[end : end + 2]]
                if french and following in (["et", "demie"], ["et", "demi"], ["et", "quart"]):
                    value += Fraction(unit, DENOMINATORS[following[1]])
                    end += 2
                    following = [found.group() for found in tokens[end : end + 2]]
        if following and (
            following[0] == "%" or following[0] in RU_PERCENT or following == ["pour", "cent"]
        ):
            kind = "percent"
            end += 2 if following == ["pour", "cent"] else 1
        if value is not None and kind == "cardinal" and value.denominator != 1:
            kind = "fraction"
        # Un article isolé ou un pronom numérique n’apporte pas un signal assez précis.
        if value is not None and (value != 1 or kind != "cardinal" or token.isdecimal()):
            output[(kind, value)] += 1
        i = end
    return output
