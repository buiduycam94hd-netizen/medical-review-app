from schemas.review_schema import ReviewSpec
from services.claim_extractor import extract_review_claims


def build_review() -> ReviewSpec:
    return ReviewSpec.model_validate(
        {
            "title": "Test review",
            "short_title": "Test",
            "sections": [
                {
                    "title": "Điều trị",
                    "level": 2,
                    "blocks": [
                        {
                            "type": "paragraph",
                            "text": (
                                "Norepinephrine được dùng ở liều "
                                "0,05 mcg/kg/phút trong thử nghiệm."
                            ),
                        },
                        {
                            "type": "bullet",
                            "bold_text": "Theo dõi: ",
                            "text": "Đánh giá huyết áp động mạch liên tục.",
                        },
                    ],
                }
            ],
            "references": ["Source guideline"],
        }
    )


def test_extract_review_claims_and_numbers():
    claims = extract_review_claims(build_review())

    assert len(claims) == 2
    assert claims[0].high_risk is True
    assert "0.05" in claims[0].numeric_tokens[0].replace(",", ".")
