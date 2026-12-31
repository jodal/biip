import datetime as dt
from collections.abc import Iterable
from decimal import Decimal

import pytest

from biip import ParseConfig, ParseError
from biip.gs1_application_identifiers import GS1ApplicationIdentifier
from biip.gs1_element_strings import GS1ElementString, GS1ElementStrings
from biip.gs1_messages import GS1Message
from biip.gs1_prefixes import GS1CompanyPrefix, GS1Prefix
from biip.gtin import Gtin, GtinFormat
from biip.rcn import Rcn, RcnRegion


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (
            "010703206980498815210526100329",
            GS1Message(
                value="010703206980498815210526100329",
                element_strings=GS1ElementStrings(
                    [
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("01"),
                            value="07032069804988",
                            pattern_groups=["07032069804988"],
                            gtin=Gtin(
                                value="07032069804988",
                                format=GtinFormat.GTIN_13,
                                prefix=GS1Prefix(value="703", usage="GS1 Norway"),
                                company_prefix=GS1CompanyPrefix(value="703206"),
                                item_reference="980498",
                                payload="703206980498",
                                check_digit=8,
                            ),
                        ),
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("15"),
                            value="210526",
                            pattern_groups=["210526"],
                            date=dt.date(2021, 5, 26),
                        ),
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("10"),
                            value="0329",
                            pattern_groups=["0329"],
                        ),
                    ]
                ),
            ),
        ),
        (
            "800307071324001022085952",
            GS1Message(
                value="800307071324001022085952",
                element_strings=GS1ElementStrings(
                    [
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("8003"),
                            value="07071324001022085952",
                            pattern_groups=["0", "7071324001022", "085952"],
                        )
                    ]
                ),
            ),
        ),
    ],
)
def test_parse(value: str, expected: GS1Message) -> None:
    assert GS1Message.parse(value) == expected


@pytest.mark.parametrize(
    ("value", "separator_chars", "expected_hri"),
    [
        (
            # Variable-length lot number field last, all OK.
            "010703206980498815210526100329",
            ("\x1d",),
            "(01)07032069804988(15)210526(10)0329",
        ),
        (
            # Variable-length lot number field in the middle, consuming the
            # best before date field at the end.
            "010703206980498810032915210526",
            ("\x1d",),
            "(01)07032069804988(10)032915210526",
        ),
        (
            # Variable-length lot number field in the middle, end marked with
            # default separator character.
            "0107032069804988100329\x1d15210526",
            ("\x1d",),
            "(01)07032069804988(10)0329(15)210526",
        ),
        (
            # Variable-length lot number field in the middle, end marked with
            # custom separator character.
            "0107032069804988100329|15210526",
            ("|",),
            "(01)07032069804988(10)0329(15)210526",
        ),
        (
            # Unrealistic corner case just to exercise the code:
            # Two variable-length fields marked with different separators
            "0107032069804988100329|2112345\x1d15210526",
            ("|", "\x1d"),
            "(01)07032069804988(10)0329(21)12345(15)210526",
        ),
    ],
)
def test_parse_with_separator_char(
    value: str, separator_chars: Iterable[str], expected_hri: str
) -> None:
    assert (
        GS1Message.parse(
            value,
            config=ParseConfig(separator_chars=separator_chars),
        ).as_hri()
        == expected_hri
    )


@pytest.mark.parametrize(
    ("value", "config", "expected"),
    [
        (
            # Invalid date "000000"
            "15000000",
            ParseConfig(gs1_element_strings_verify_date=False),
            GS1Message(
                value="15000000",
                element_strings=GS1ElementStrings(
                    [
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("15"),
                            value="000000",
                            pattern_groups=["000000"],
                            date=None,
                        )
                    ]
                ),
            ),
        ),
    ],
)
def test_parse_with_invalid_element_values(
    value: str,
    config: ParseConfig,
    expected: GS1Message,
) -> None:
    assert GS1Message.parse(value, config=config) == expected


def test_parse_with_too_long_separator_char_fails() -> None:
    with pytest.raises(
        ValueError,
        match=(
            r"^All separator characters must be exactly 1 character long, "
            r"got \['--'\].$"
        ),
    ):
        GS1Message.parse(
            "10222--15210526",
            config=ParseConfig(separator_chars=["--"]),
        )


@pytest.mark.parametrize(
    ("value", "error"),
    [
        # 10 = AI for BATCH/LOT
        # 222... = Max length BATCH/LOT
        # aaa = Superflous data
        (
            "1022222222222222222222aaa",
            "Failed to get GS1 Application Identifier from 'aaa'.",
        ),
        # Too short to match optional time group (as this is really a GTIN-13)
        ("701103020185", "Failed to get GS1 Application Identifier from '85'."),
    ],
)
def test_parse_fails_if_unparsed_data_left(value: str, error: str) -> None:
    with pytest.raises(ParseError) as exc_info:
        GS1Message.parse(value)

    assert str(exc_info.value) == error


@pytest.mark.parametrize(
    ("value", "expected_hri"),
    [
        # A separator at the end of the string is never needed.
        ("15210526100329\x1d", "(15)210526(10)0329"),
        # 15... is a fixed length date, and should not end with a separator.
        ("15210526\x1d100329", "(15)210526(10)0329"),
        # Double separator chars are ignored.
        (
            "0107032069804988100329\x1d\x1d15210526",
            "(01)07032069804988(10)0329(15)210526",
        ),
    ],
)
def test_parse_ignores_redundant_separator_chars(value: str, expected_hri: str) -> None:
    assert GS1Message.parse(value).as_hri() == expected_hri


def test_parse_strips_surrounding_whitespace() -> None:
    message = GS1Message.parse("  \t 800307071324001022085952 \n  ")

    assert message.value == "800307071324001022085952"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (
            GS1ElementStrings(
                [
                    GS1ElementString(
                        ai=GS1ApplicationIdentifier.extract("17"),
                        value="221231",
                        pattern_groups=["221231"],
                        date=dt.date(2022, 12, 31),
                    )
                ]
            ),
            GS1Message(
                value="17221231",
                element_strings=GS1ElementStrings(
                    [
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("17"),
                            value="221231",
                            pattern_groups=["221231"],
                            date=dt.date(2022, 12, 31),
                        )
                    ]
                ),
            ),
        ),
        (
            GS1ElementStrings(
                [
                    GS1ElementString(
                        ai=GS1ApplicationIdentifier.extract("10"),
                        value="123",
                        pattern_groups=["123"],
                    ),
                    GS1ElementString(
                        ai=GS1ApplicationIdentifier.extract("17"),
                        value="221231",
                        pattern_groups=["221231"],
                        date=dt.date(2022, 12, 31),
                    ),
                ]
            ),
            GS1Message(
                value="10123\x1d17221231",
                element_strings=GS1ElementStrings(
                    [
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("10"),
                            value="123",
                            pattern_groups=["123"],
                        ),
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("17"),
                            value="221231",
                            pattern_groups=["221231"],
                            date=dt.date(2022, 12, 31),
                        ),
                    ]
                ),
            ),
        ),
    ],
)
def test_from_element_strings(
    value: GS1ElementStrings,
    expected: GS1Message,
) -> None:
    assert GS1Message.from_element_strings(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (
            "(17)221231",
            GS1Message(
                value="17221231",
                element_strings=GS1ElementStrings(
                    [
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("17"),
                            value="221231",
                            pattern_groups=["221231"],
                            date=dt.date(2022, 12, 31),
                        )
                    ]
                ),
            ),
        ),
        (
            "(10)123(17)221231",
            GS1Message(
                value="10123\x1d17221231",
                element_strings=GS1ElementStrings(
                    [
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("10"),
                            value="123",
                            pattern_groups=["123"],
                        ),
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("17"),
                            value="221231",
                            pattern_groups=["221231"],
                            date=dt.date(2022, 12, 31),
                        ),
                    ]
                ),
            ),
        ),
        (
            "(17)221231(10)123",
            GS1Message(
                value="1722123110123",
                element_strings=GS1ElementStrings(
                    [
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("17"),
                            value="221231",
                            pattern_groups=["221231"],
                            date=dt.date(2022, 12, 31),
                        ),
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("10"),
                            value="123",
                            pattern_groups=["123"],
                        ),
                    ]
                ),
            ),
        ),
        (
            "(90)N.IGK(7241)28",
            GS1Message(
                value="90N.IGK\x1d724128",
                element_strings=GS1ElementStrings(
                    [
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("90"),
                            value="N.IGK",
                            pattern_groups=["N.IGK"],
                        ),
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("7241"),
                            value="28",
                            pattern_groups=["28"],
                        ),
                    ]
                ),
            ),
        ),
        (
            "(711)?ABC(10)123",
            GS1Message(
                value="711?ABC\x1d10123",
                element_strings=GS1ElementStrings(
                    [
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("711"),
                            value="?ABC",
                            pattern_groups=["?ABC"],
                        ),
                        GS1ElementString(
                            ai=GS1ApplicationIdentifier.extract("10"),
                            value="123",
                            pattern_groups=["123"],
                        ),
                    ]
                ),
            ),
        ),
    ],
)
def test_parse_hri(value: str, expected: GS1Message) -> None:
    assert GS1Message.parse_hri(value) == expected


def test_parse_hri_with_gtin_with_variable_weight() -> None:
    result = GS1Message.parse_hri(
        "(01)02302148210869",
        config=ParseConfig(rcn_region=RcnRegion.NORWAY),
    )

    gs1_gtin = result.element_strings.get(ai="01")
    assert gs1_gtin
    gtin = gs1_gtin.gtin
    assert isinstance(gtin, Rcn)
    assert gtin.weight == Decimal("1.086")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("  \t (17)221231 \n  ", "17221231"),
        ("(01) 07032069804988 (15) 210526", "010703206980498815210526"),
        ("(10) ABC 123\t(17)221231", "10ABC123\x1d17221231"),
    ],
)
def test_parse_hri_ignores_whitespace(value: str, expected: str) -> None:
    message = GS1Message.parse_hri(value)

    assert message.value == expected


@pytest.mark.parametrize(
    "value",
    [
        "010703206980498815210526100329",
        "90N.IGK\x1d724128",
        "711?ABC\x1d10123",
    ],
)
def test_parse_hri_roundtrip(value: str) -> None:
    message = GS1Message.parse(value)

    assert GS1Message.parse_hri(message.as_hri()) == message


@pytest.mark.parametrize(
    "value",
    [
        "",  # Empty string
        "17221231",  # Valid data, but no parenthesis
        "aaa(17)221231",  # Valid data, but extra data in front
    ],
)
def test_parse_hri_fails_if_not_starting_with_parenthesis(value: str) -> None:
    with pytest.raises(ParseError) as exc_info:
        GS1Message.parse_hri(value)

    assert str(exc_info.value) == (
        f"Expected HRI string {value!r} to start with a parenthesis."
    )


@pytest.mark.parametrize(
    "value",
    [
        "(15)",  # Valid start of string, but no data
    ],
)
def test_parse_hri_fails_if_no_pattern_matches(value: str) -> None:
    with pytest.raises(ParseError) as exc_info:
        GS1Message.parse_hri(value)

    assert str(exc_info.value) == (
        "Could not find any GS1 Application Identifiers in "
        f"{value!r}. Expected format: '(AI)DATA(AI)DATA'."
    )


@pytest.mark.parametrize(
    "value",
    [
        "(10)LOT(A)",  # Parenthesis in data at end of string
        "(10)LOT(A)5(15)210526",  # Parenthesis in data before another AI
        "(10)LOT(",  # Unclosed parenthesis
        "(10)(15)210526",  # AI without data before another AI
        "(15)210526(10)",  # AI without data at end of string
    ],
)
def test_parse_hri_fails_if_text_is_left_over(value: str) -> None:
    with pytest.raises(ParseError) as exc_info:
        GS1Message.parse_hri(value)

    assert str(exc_info.value) == (
        f"Could not parse all of {value!r}. "
        "Expected format: '(AI)DATA(AI)DATA', where DATA cannot contain '('."
    )


@pytest.mark.parametrize(
    "value",
    [
        "(1)15210526",
    ],
)
def test_parse_hri_fails_if_ai_is_unknown(value: str) -> None:
    with pytest.raises(ParseError) as exc_info:
        GS1Message.parse_hri(value)

    assert str(exc_info.value) == (
        "Unknown GS1 Application Identifier '1' in '(1)15210526'."
    )


@pytest.mark.parametrize(
    ("value", "ai_code", "element_string"),
    [
        # Characters outside the GS1 AI encodable character set
        ("(90)ABæøå(15)210526", "90", "90ABæøå"),
        # Too long date
        ("(01)07032069804988(15)21052612345", "15", "1521052612345"),
        # Too long product number
        ("(01)070320698049881", "01", "01070320698049881"),
    ],
)
def test_parse_hri_fails_if_data_does_not_match_full_pattern(
    value: str, ai_code: str, element_string: str
) -> None:
    ai = GS1ApplicationIdentifier.extract(ai_code)

    with pytest.raises(ParseError) as exc_info:
        GS1Message.parse_hri(value)

    assert str(exc_info.value) == (
        f"Failed to match {element_string!r} with GS1 AI {ai} pattern '{ai.pattern}'."
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (
            "010703206980498815210526100329",
            "(01)07032069804988(15)210526(10)0329",
        )
    ],
)
def test_as_hri(value: str, expected: str) -> None:
    assert GS1Message.parse(value).as_hri() == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (
            "010703206980498815210526100329",
            "https://id.gs1.org/01/07032069804988/10/0329?15=210526",
        ),
        (
            "010952123454321310a/b%c",
            "https://id.gs1.org/01/09521234543213/10/a%2Fb%25c",
        ),
    ],
)
def test_as_gs1_digital_link_uri(value: str, expected: str) -> None:
    assert GS1Message.parse(value).as_gs1_digital_link_uri().value == expected


@pytest.mark.parametrize(
    "value",
    [
        "010703206980498815210526100329",
        '010952123454321310a/b%c\x1d21!"%&()*+,-./:;<=>?_x',
    ],
)
def test_gs1_digital_link_uri_roundtrip(value: str) -> None:
    message = GS1Message.parse(value)

    assert message.as_gs1_digital_link_uri().as_gs1_message() == message


@pytest.mark.parametrize(
    ("value", "ai", "expected"),
    [
        ("010703206980498815210526100329", "01", ["07032069804988"]),
        ("010703206980498815210526100329", "15", ["210526"]),
        ("010703206980498815210526100329", "37", []),
        ("7230EM123\x1d7231EM456\x1d7232EM789", "7231", ["EM456"]),
        (
            "7230EM123\x1d7231EM456\x1d7232EM789",
            "723",
            ["EM123", "EM456", "EM789"],
        ),
    ],
)
def test_filter_element_strings_by_ai(value: str, ai: str, expected: list[str]) -> None:
    matches = GS1Message.parse(value).element_strings.filter(ai=ai)

    assert [element_string.value for element_string in matches] == expected


@pytest.mark.parametrize(
    ("value", "data_title", "expected"),
    [
        ("010703206980498815210526100329", "GTIN", ["07032069804988"]),
        ("010703206980498815210526100329", "BEST BY", ["210526"]),
        ("010703206980498815210526100329", "COUNT", []),
        (
            "7230EM123\x1d7231EM456\x1d7232EM789",
            "CERT",
            ["EM123", "EM456", "EM789"],
        ),
    ],
)
def test_filter_element_strings_by_data_title(
    value: str, data_title: str, expected: list[str]
) -> None:
    matches = GS1Message.parse(value).element_strings.filter(data_title=data_title)

    assert [element_string.value for element_string in matches] == expected


@pytest.mark.parametrize(
    ("value", "ai", "expected"),
    [
        ("010703206980498815210526100329", "01", "07032069804988"),
        ("010703206980498815210526100329", "15", "210526"),
        ("010703206980498815210526100329", "10", "0329"),
        ("010703206980498815210526100329", "37", None),
        ("7230EM123\x1d7231EM456\x1d7232EM789", "7231", "EM456"),
        ("7230EM123\x1d7231EM456\x1d7232EM789", "723", "EM123"),
    ],
)
def test_get_element_string_by_ai(value: str, ai: str, expected: str | None) -> None:
    element_string = GS1Message.parse(value).element_strings.get(ai=ai)

    if expected is None:
        assert element_string is None
    else:
        assert element_string is not None
        assert element_string.value == expected


@pytest.mark.parametrize(
    ("value", "data_title", "expected"),
    [
        ("010703206980498815210526100329", "GTIN", "07032069804988"),
        ("010703206980498815210526100329", "BEST BY", "210526"),
        ("010703206980498815210526100329", "BATCH", "0329"),
        ("010703206980498815210526100329", "COUNT", None),
        ("7230EM123\x1d7231EM456\x1d7232EM789", "CERT # 1", "EM456"),
        ("7230EM123\x1d7231EM456\x1d7232EM789", "CERT", "EM123"),
    ],
)
def test_get_element_string_by_data_title(
    value: str, data_title: str, expected: str | None
) -> None:
    element_string = GS1Message.parse(value).element_strings.get(data_title=data_title)

    if expected is None:
        assert element_string is None
    else:
        assert element_string is not None
        assert element_string.value == expected


def test_filter_element_strings_by_ai_instance() -> None:
    ai = GS1ApplicationIdentifier.extract("01")
    msg = GS1Message.parse("010703206980498815210526100329")

    element_string = msg.element_strings.get(ai=ai)

    assert element_string is not None
    assert element_string.value == "07032069804988"
