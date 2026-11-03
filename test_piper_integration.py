from app.schemas.production_story import ProductionStory, ProductionScene
from app.services.audio_asset_builder import AudioAssetBuilder
from app.services.audio_provider_factory import AudioProviderFactory
from app.orchestrator.audio_asset_pipeline import AudioAssetPipeline


production = ProductionStory(
    production_id="production_piper_integration",
    title="Piper Integration Test",
    tamil_title="பைப்பர் ஒருங்கிணைப்பு சோதனை",
    target_duration_minutes=1,
    language="ta",
    characters=["narrator", "prince"],
    scenes=[
        ProductionScene(
            scene_id="scene_001",
            order=1,
            duration_seconds=30,
            title="Opening",
            purpose="Introduce the story.",
            narration="ஒரு அழகான நாட்டில் ஒரு இளம் இளவரசன் வாழ்ந்து வந்தான்.",
            dialogue=[
                "இந்த உலகம் மிகவும் அழகாக இருக்கிறது."
            ],
            characters=["prince"],
            location="royal garden",
            character_actions=["walks through the garden"],
            character_expressions=["happy"],
            camera_direction="wide establishing shot",
            visual_description="A beautiful royal garden.",
            transition="fade in",
            music_mood=None,
            sound_effects=[],
        )
    ],
    global_visual_style="cinematic 3D animated fairy tale",
    narration_style="warm Tamil storyteller",
    music_style="gentle orchestral fairy tale",
)


builder = AudioAssetBuilder()
assets = builder.build(production)

print("ASSETS BUILT:", len(assets))

for asset in assets:
    print(
        asset.asset_id,
        "|",
        asset.audio_type,
        "|",
        asset.text,
    )


provider = AudioProviderFactory.create()

print("PROVIDER:", provider.name)

pipeline = AudioAssetPipeline(
    audio_provider=provider,
)

result = pipeline.process(assets)

print("SUCCESS:", result.success)
print("GENERATED:", len(result.assets))
print("ERRORS:", result.errors)

for asset in result.assets:
    print(
        asset.asset_id,
        "|",
        asset.status,
        "|",
        asset.file_path,
    )
