from app.agents.validation_agent import ValidationAgent
from app.schemas.story import CanonicalStory
from app.schemas.scene import StoryChoice

def create_valid_story() -> CanonicalStory:

    return CanonicalStory.model_validate(
        {
            "metadata": {
                "story_id": "story001",
                "title": "முயலின் புத்திசாலித்தனம்",
                "tamil_title": "முயலின் புத்திசாலித்தனம்",
                "language": "ta",
                "age_group": "6-8",
                "category": "கதை",
                "tags": ["முயல்", "அறிவு"],
                "estimated_duration_minutes": 2,
            },
            "source": {
                "source_id": "src001",
                "source_type": "original",
                "url": None,
                "title": None,
                "author": None,
                "publisher": None,
                "language": "ta",
                "fetched_at": None,
                "content_hash": None,
            },
            "rights": {
                "status": "UNKNOWN",
                "reason": (
                    "Rights information was not provided "
                    "with the source."
                ),
                "license_name": None,
                "attribution_required": False,
                "attribution_text": None,
                "human_review_required": True,
            },
            "characters": [
                {
                    "character_id": "char001",
                    "name": "முயல்",
                    "tamil_name": "முயல்",
                    "role": "protagonist",
                    "species": "விலங்கு",
                    "age_description": "சிறிய",
                    "personality": ["புத்திசாலி"],
                    "appearance": "சிறிய வெள்ளை முயல்",
                    "abilities": ["வேகமாக சிந்தித்தல்"],
                    "relationships": [],
                    "voice_notes": None,
                }
            ],
            "scenes": [
                {
                    "scene_id": "scene001",
                    "order": 1,
                    "scene_type": "narration",
                    "title": "காட்டில் முயல்",
                    "summary": "முயல் காட்டில் வாழ்கிறது.",
                    "narration": (
                        "ஒரு சிறிய முயல் காட்டில் "
                        "வாழ்ந்து வந்தது."
                    ),
                    "dialogue": [],
                    "visual_description": "பசுமையான காடு",
                    "background_description": "மரங்கள்",
                    "music_mood": "மகிழ்ச்சி",
                    "sound_effects": [],
                    "choices": [],
                    "estimated_duration_seconds": 60,
                },
                {
                    "scene_id": "scene002",
                    "order": 2,
                    "scene_type": "ending",
                    "title": "முயலின் தீர்வு",
                    "summary": "முயல் பிரச்சனையை தீர்க்கிறது.",
                    "narration": (
                        "முயல் தனது அறிவைப் "
                        "பயன்படுத்தியது."
                    ),
                    "dialogue": [],
                    "visual_description": "முயல் உதவுகிறது",
                    "background_description": "காடு",
                    "music_mood": "வெற்றி",
                    "sound_effects": [],
                    "choices": [],
                    "estimated_duration_seconds": 60,
                },
            ],
            "learning": {
                "moral": "அறிவைப் பயன்படுத்தி பிரச்சனைகளை தீர்க்கலாம்.",
                "values": ["அறிவு", "உதவி"],
                "vocabulary": [
                    {
                        "word": "முயல்",
                        "tamil_meaning": "ஒரு விலங்கு",
                        "example_sentence": (
                            "முயல் காட்டில் வாழ்கிறது."
                        ),
                    }
                ],
                "quiz": [
                    {
                        "question": "முயல் எங்கு வாழ்கிறது?",
                        "options": [
                            "காடு",
                            "நகரம்",
                            "கடல்",
                        ],
                        "correct_answer": "காடு",
                        "explanation": (
                            "முயல் காட்டில் வாழ்கிறது."
                        ),
                    }
                ],
            },
            "content_warnings": [],
            "created_by": "Kadhai Koodu Story Factory",
            "schema_version": "1.0.0",
        }
    )


def test_valid_story_passes_validation():

    story = create_valid_story()

    validator = ValidationAgent()

    result = validator.validate(story)

    assert result.valid is True
    assert result.errors == []


def test_invalid_quiz_answer_does_not_block_basic_story():
    story = create_valid_story()

    story.learning.quiz[0].correct_answer = "மலை"

    validator = ValidationAgent()

    result = validator.validate(story)

    assert result.valid is True

    assert not any(
        issue.code == "INVALID_QUIZ_ANSWER"
        for issue in result.errors
    )


def test_invalid_scene_reference_is_detected():

    story = create_valid_story()

    story.scenes[0].choices = [
        StoryChoice(
            choice_id="choice001",
            text="அடுத்த இடத்திற்குச் செல்",
            consequence=None,
            next_scene_id="scene999",
        )
    ]

    validator = ValidationAgent()

    result = validator.validate(story)

    assert result.valid is False

    assert any(
        issue.code == "INVALID_SCENE_REFERENCE"
        for issue in result.errors
    )
    
def test_unknown_rights_require_human_review():

    story = create_valid_story()

    story.rights.human_review_required = False

    validator = ValidationAgent()

    result = validator.validate(story)

    assert result.valid is False

    assert any(
        issue.code == "RIGHTS_REVIEW_MISSING"
        for issue in result.errors
    )
