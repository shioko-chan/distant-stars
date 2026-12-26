#include "VisualReviewRunner.h"
#include "ResidenceScene.h"
#include "ProceduralScene.h"
#include "NativeRenderer.h"
#include "Async/Async.h"
#include "Camera/CameraActor.h"
#include "Dom/JsonObject.h"
#include "DynamicRHI.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/EngineVersion.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "ProfilingDebugging/CsvProfiler.h"
#include "RHI.h"
#include "RHIStrings.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "ShaderCompiler.h"
#include "UnrealClient.h"

AVisualReviewRunner::AVisualReviewRunner()
{
    PrimaryActorTick.bCanEverTick = true;
}
void AVisualReviewRunner::Fail(const FString &Message)
{
    UE_LOG(LogTemp, Error, TEXT("REVIEW_FAILED: %s"), *Message);
    SetActorTickEnabled(false);
    FPlatformMisc::RequestExitWithStatus(false, 1);
}
void AVisualReviewRunner::BeginPlay()
{
    Super::BeginPlay();
    Started = FPlatformTime::Seconds();
    FString Label;
    FParse::Value(FCommandLine::Get(), TEXT("DSReview="), Label);
    if (Label.IsEmpty() || Label.Contains(TEXT("/")) || Label.Contains(TEXT("\\")) ||
        Label.Contains(TEXT("..")))
    {
        Fail(TEXT("Invalid review label"));
        return;
    }
    Directory = FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("Review") / Label);
    FString Text;
    if (!FFileHelper::LoadFileToString(Text, *(Directory / TEXT("cameras.json"))) ||
        !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Config) || !Config)
    {
        Fail(TEXT("Missing review camera manifest"));
        return;
    }
    for (const auto &Value : Config->GetArrayField(TEXT("cameras")))
        Cameras.Add(Value->AsObject());
    for (TActorIterator<AResidenceScene> It(GetWorld()); It; ++It)
        It->SetReviewTime(Config->GetNumberField(TEXT("seconds")));
    if (auto Player = GetWorld()->GetFirstPlayerController())
    {
        Player->bAutoManageActiveCameraTarget = false;
        Player->bShowMouseCursor = false;
        Player->SetInputMode(FInputModeGameOnly());
    }
#if CSV_PROFILER
    FCsvProfiler::Get()->OnCSVProfileFinished().AddUObject(this, &AVisualReviewRunner::CaptureFinished);
#else
    Fail(TEXT("Review requires a build with CSV profiling enabled"));
    return;
#endif
    FScreenshotRequest::OnScreenshotRequestProcessed().AddUObject(this,
                                                                  &AVisualReviewRunner::ScreenshotFinished);
    for (TActorIterator<AProceduralScene> It(GetWorld()); It; ++It)
        It->Activate(GetWorld()->GetFirstPlayerController());
    NextCamera();
}
void AVisualReviewRunner::NextCamera()
{
    ++CameraIndex;
    if (CameraIndex >= Cameras.Num())
    {
        UE_LOG(LogTemp, Display, TEXT("REVIEW_COMPLETE: %s"), *Directory);
        FFileHelper::SaveStringToFile(TEXT("complete\n"), *(Directory / TEXT("complete.txt")));
        SetActorTickEnabled(false);
        FPlatformMisc::RequestExitWithStatus(false, 0);
        return;
    }
    const FName Name(*Cameras[CameraIndex]->GetStringField(TEXT("name")));
    ACameraActor *Camera = nullptr;
    for (TActorIterator<ACameraActor> It(GetWorld()); It; ++It)
        if (It->ActorHasTag(Name))
        {
            Camera = *It;
            break;
        }
    if (!Camera)
    {
        Fail(TEXT("Missing tagged CameraActor: ") + Name.ToString());
        return;
    }
    const TArray<TSharedPtr<FJsonValue>> *Packets = nullptr;
    if (Cameras[CameraIndex]->TryGetArrayField(TEXT("packets"), Packets))
        for (TActorIterator<AProceduralScene> It(GetWorld()); It; ++It)
        {
            for (const auto &Packet : *Packets)
            {
                TArray<uint8> Bytes;
                if (!FFileHelper::LoadFileToArray(Bytes, *(FPaths::ProjectSavedDir() / TEXT("Review") / Packet->AsString())) || Bytes.Num() < 16)
                { Fail(TEXT("Missing review DSG1 packet")); return; }
                uint32 Header[4]; FMemory::Memcpy(Header, Bytes.GetData(), 16);
                const uint64 Start = Align(uint64(16) + Header[2], uint64(4));
                if (Header[0] != 0x31475344 || Header[1] != 1 || Start + Header[3] != uint64(Bytes.Num()))
                { Fail(TEXT("Invalid review DSG1 packet")); return; }
                FUTF8ToTCHAR Text(reinterpret_cast<const ANSICHAR *>(Bytes.GetData()+16), Header[2]);
                TSharedPtr<FJsonObject> Message;
                if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(FString(Text.Length(),Text.Get())), Message))
                { Fail(TEXT("Invalid review metadata")); return; }
                FString Error;
                if (!It->ApplyGeometry(Message, MakeArrayView(Bytes.GetData()+Start, int32(Header[3])), Error))
                { Fail(Error); return; }
            }
            It->Renderer->UpdateView(Camera->GetActorLocation(), Camera->GetActorForwardVector(),
                                      Cameras[CameraIndex]->GetNumberField(TEXT("fov")), Config->GetNumberField(TEXT("height")));
        }
    GetWorld()->GetFirstPlayerController()->SetViewTarget(Camera);
    WarmFrames = 0;
    bCapturing = false;
    bCaptureFinished = false;
    UE_LOG(LogTemp, Display, TEXT("REVIEW_CAMERA: %s"), *Name.ToString());
}
void AVisualReviewRunner::Tick(float Delta)
{
    Super::Tick(Delta);
    if (!Config || CameraIndex < 0 || CameraIndex >= Cameras.Num())
        return;
    GetWorld()->TimeSeconds = Config->GetNumberField(TEXT("seconds"));
    if (FPlatformTime::Seconds() - Started > 1800)
    {
        Fail(TEXT("Capture exceeded 30 minute time limit"));
        return;
    }
    if (bCaptureFinished)
    {
        auto Metadata = MakeShared<FJsonObject>();
        Metadata->SetStringField(TEXT("camera"), Cameras[CameraIndex]->GetStringField(TEXT("name")));
        Metadata->SetObjectField(TEXT("pose"), Cameras[CameraIndex]);
        Metadata->SetStringField(TEXT("capture"), CaptureFilename);
        Metadata->SetNumberField(TEXT("scene_seconds"), Config->GetNumberField(TEXT("seconds")));
        Metadata->SetNumberField(TEXT("world_frame_start"), CaptureStartFrame);
        Metadata->SetNumberField(TEXT("world_frame_end"), GFrameCounter);
        Metadata->SetStringField(TEXT("engine_version"), FEngineVersion::Current().ToString());
        Metadata->SetStringField(TEXT("rhi"), GDynamicRHI->GetName());
        Metadata->SetStringField(TEXT("feature_level"), LexToString(GMaxRHIFeatureLevel));
#if WITH_EDITOR
        Metadata->SetStringField(TEXT("capture_mode"), TEXT("editor -game / no browser UI / static scene"));
#else
        Metadata->SetStringField(TEXT("capture_mode"), TEXT("packaged development / no browser UI / static scene"));
#endif
        auto Size = GEngine->GameViewport->Viewport->GetSizeXY();
        Metadata->SetNumberField(TEXT("width"), Size.X);
        Metadata->SetNumberField(TEXT("height"), Size.Y);
        auto Variables = MakeShared<FJsonObject>();
        for (auto Name : {TEXT("r.ScreenPercentage"),
                          TEXT("r.AntiAliasingMethod"),
                          TEXT("r.DynamicRes.OperationMode"),
                          TEXT("r.DynamicGlobalIlluminationMethod"),
                          TEXT("r.ReflectionMethod"),
                          TEXT("r.Lumen.HardwareRayTracing"),
                          TEXT("r.RayTracing"),
                          TEXT("r.SecondaryScreenPercentage.GameViewport"),
                          TEXT("r.Shadow.Virtual.Enable"),
                          TEXT("r.Shadow.Virtual.Clipmap.LastLevel"),
                          TEXT("r.Shadow.Virtual.ResolutionLodBiasDirectional"),
                          TEXT("r.VSync"),
                          TEXT("t.MaxFPS"),
                          TEXT("sg.ViewDistanceQuality"),
                          TEXT("sg.ShadowQuality"),
                          TEXT("sg.GlobalIlluminationQuality"),
                          TEXT("sg.ReflectionQuality"),
                          TEXT("sg.PostProcessQuality"),
                          TEXT("sg.TextureQuality"),
                          TEXT("sg.EffectsQuality"),
                          TEXT("sg.FoliageQuality"),
                          TEXT("sg.ShadingQuality")})
            if (auto C = IConsoleManager::Get().FindConsoleVariable(Name))
                Variables->SetStringField(Name, C->GetString());
        Metadata->SetObjectField(TEXT("console_variables"), Variables);
        FString Json;
        FJsonSerializer::Serialize(Metadata, TJsonWriterFactory<>::Create(&Json));
        FFileHelper::SaveStringToFile(
            Json, *(Directory / (Cameras[CameraIndex]->GetStringField(TEXT("name")) + TEXT(".json"))));
        NextCamera();
        return;
    }
    if (bCapturing || bScreenshotPending)
        return;
#if WITH_EDITOR
    if (GShaderCompilingManager && GShaderCompilingManager->IsCompiling())
    {
        WarmFrames = 0;
        return;
    }
#endif
    if (++WarmFrames < Config->GetNumberField(TEXT("warmupFrames")))
        return;
    const auto Size = GEngine->GameViewport->Viewport->GetSizeXY();
    if (Size.X != Config->GetNumberField(TEXT("width")) || Size.Y != Config->GetNumberField(TEXT("height")))
    {
        Fail(FString::Printf(TEXT("Viewport is %dx%d, expected 1920x1080"), Size.X, Size.Y));
        return;
    }
    bScreenshotPending = true;
    GEngine->Exec(GetWorld(), TEXT("ProfileGPU"));
    FScreenshotRequest::RequestScreenshot(
        Directory / (Cameras[CameraIndex]->GetStringField(TEXT("name")) + TEXT(".png")), false, false);
}
void AVisualReviewRunner::ScreenshotFinished()
{
    if (!bScreenshotPending)
        return;
    const FString Name = Cameras[CameraIndex]->GetStringField(TEXT("name"));
    if (!FPaths::FileExists(Directory / (Name + TEXT(".png"))))
    {
        Fail(TEXT("Screenshot was not saved: ") + Name);
        return;
    }
    bScreenshotPending = false;
    bCapturing = true;
    CaptureStartFrame = GFrameCounter;
#if CSV_PROFILER
    FCsvProfiler::Get()->BeginCapture(Config->GetNumberField(TEXT("captureFrames")), Directory,
                                     Name + TEXT(".csv"));
#endif
}
void AVisualReviewRunner::CaptureFinished(const FString &Filename)
{
    AsyncTask(ENamedThreads::GameThread, [Weak = TWeakObjectPtr<AVisualReviewRunner>(this), Filename]() {
        if (Weak.IsValid())
        {
            Weak->CaptureFilename = Filename;
            Weak->bCaptureFinished = true;
        }
    });
}
void AVisualReviewRunner::EndPlay(const EEndPlayReason::Type Reason)
{
#if CSV_PROFILER
    FCsvProfiler::Get()->OnCSVProfileFinished().RemoveAll(this);
#endif
    FScreenshotRequest::OnScreenshotRequestProcessed().RemoveAll(this);
    Super::EndPlay(Reason);
}
