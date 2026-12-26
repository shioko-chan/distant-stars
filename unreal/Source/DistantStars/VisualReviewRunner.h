#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "VisualReviewRunner.generated.h"
class FJsonObject;
class ACameraActor;
/** Opt-in development capture harness. No browser/protocol or gameplay state is changed. */
UCLASS(NotBlueprintable, NotPlaceable)
class AVisualReviewRunner : public AActor
{
    GENERATED_BODY()
  public:
    AVisualReviewRunner();
    virtual void BeginPlay() override;
    virtual void Tick(float Delta) override;
    virtual void EndPlay(const EEndPlayReason::Type Reason) override;

  private:
    FString Directory;
    TSharedPtr<FJsonObject> Config;
    TArray<TSharedPtr<FJsonObject>> Cameras;
    int32 CameraIndex = -1;
    int32 WarmFrames = 0;
    bool bCapturing = false;
    bool bScreenshotPending = false;
    bool bCaptureFinished = false;
    double Started = 0;
    uint64 CaptureStartFrame = 0;
    FString CaptureFilename;
    void NextCamera();
    void ScreenshotFinished();
    void CaptureFinished(const FString &Filename);
    void Fail(const FString &Message);
};
