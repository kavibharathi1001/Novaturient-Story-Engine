import argparse
import sys
from pathlib import Path

# Ensure the project root is available when this script
# is launched directly from the scripts directory.
PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.orchestrator.story_to_video_orchestrator import (
    StoryToVideoOrchestrator,
)
from app.schemas.source_request import SourceRequest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate a Tamil cartoon video from a story."
    )

    parser.add_argument(
        "--text-file",
        required=True,
        help="Path to a UTF-8 text file containing the story.",
    )
    parser.add_argument("--title", default=None)
    parser.add_argument(
        "--source-type",
        choices=["original", "public_domain", "licensed"],
        default="original",
    )
    parser.add_argument(
        "--rights-confirmed",
        action="store_true",
        help="Confirm that you have the rights to use the supplied content.",
    )
    parser.add_argument("--license-name", default=None)
    parser.add_argument(
        "--attribution-required",
        action="store_true",
    )
    parser.add_argument("--attribution-text", default=None)

    return parser


def main() -> int:
    args = build_parser().parse_args()
    story_path = Path(args.text_file).expanduser()

    if not story_path.is_absolute():
        story_path = PROJECT_ROOT / story_path

    if not story_path.is_file():
        print(f"ERROR: Story file not found: {story_path}", file=sys.stderr)
        return 2

    try:
        story_text = story_path.read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeError) as exc:
        print(f"ERROR: Could not read story file: {exc}", file=sys.stderr)
        return 2

    if not story_text:
        print("ERROR: The story file is empty.", file=sys.stderr)
        return 2

    if args.attribution_required and not args.attribution_text:
        print(
            "ERROR: --attribution-required needs --attribution-text.",
            file=sys.stderr,
        )
        return 2

    request = SourceRequest(
        source_type=args.source_type,
        text=story_text,
        title=args.title or story_path.stem,
        rights_confirmed=args.rights_confirmed,
        license_name=args.license_name,
        attribution_required=args.attribution_required,
        attribution_text=args.attribution_text,
    )

    print("Kadhai Koodu Story Factory")
    print("==========================")
    print(f"Input: {story_path}")
    print(f"Title: {request.title}")
    print("Starting story-to-video production...")

    try:
        result = StoryToVideoOrchestrator().process(request)
    except Exception as exc:
        print(f"ERROR: Production could not start: {exc}", file=sys.stderr)
        return 1

    if not result.success:
        print(
            f"\nPRODUCTION FAILED at stage: {result.stage}",
            file=sys.stderr,
        )
        for error in result.errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print("\nPRODUCTION SUCCEEDED")
    print(f"Story ID: {result.story.metadata.story_id}")
    print(f"Production ID: {result.production.production_id}")

    if result.video_manifest and result.video_manifest.final_video_path:
        video_path = Path(result.video_manifest.final_video_path)

        if not video_path.is_absolute():
            video_path = PROJECT_ROOT / video_path

        if not video_path.is_file():
            print(
                f"ERROR: Final video does not exist: {video_path}",
                file=sys.stderr,
            )
            return 1

        print(f"Final video: {video_path.resolve()}")
        print(f"File size: {video_path.stat().st_size:,} bytes")
    else:
        print("ERROR: No final video path was returned.", file=sys.stderr)
        return 1

    if result.audio_manifest:
        print(f"Audio assets: {len(result.audio_manifest.assets)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
