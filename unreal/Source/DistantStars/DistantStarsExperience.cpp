#include "DistantStarsExperience.h"
#include "Async/Async.h"
#include "Dom/JsonObject.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/Level.h"
#include "Engine/LevelStreamingDynamic.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/PlayerInput.h"
#include "GenericPlatform/GenericPlatformHttp.h"
#include "HAL/IConsoleManager.h"
#include "HttpServerModule.h"
#include "HttpServerRequest.h"
#include "HttpServerResponse.h"
#include "IHttpRouter.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "NativeScene.h"
#include "SWebBrowser.h"
#include "SceneCatalog.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "UnrealClient.h"
#include "WebBrowserModule.h"

void UDistantStarsInterface::Submit(const FString &Message)
{
    if (Experience.IsValid())
        Experience->Submit(Message);
}
void ADistantStarsExperience::BeginPlay()
{
    Super::BeginPlay();
    Catalog = LoadObject<USceneCatalog>(nullptr, TEXT("/Game/Scenes/Catalog"));
    OpenInterface();
    CaptureMouse(false);
}
void ADistantStarsExperience::OpenInterface()
{
    const FString WebRoot = FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("Web"));
    if (!FPaths::FileExists(WebRoot / TEXT("index.html")))
    {
        UE_LOG(LogTemp, Error,
               TEXT("DistantStars: missing Content/Web/index.html. Build the "
                    "interface before launching."));
        return;
    }
    Router = FHttpServerModule::Get().GetHttpRouter(18766, true);
    if (!Router)
    {
        UE_LOG(LogTemp, Error,
               TEXT("DistantStars: could not bind the local interface server on "
                    "127.0.0.1:18766."));
        return;
    }
    RequestHandler = Router->RegisterRequestPreprocessor(FHttpRequestHandler::CreateLambda(
        [WebRoot, Weak = TWeakObjectPtr<ADistantStarsExperience>(this)](const FHttpServerRequest &Request,
                                                                        const FHttpResultCallback &Complete) {
            if (Request.Verb == EHttpServerRequestVerbs::VERB_POST &&
                Request.RelativePath.GetPath() == TEXT("/native/geometry"))
            {
                AsyncTask(ENamedThreads::GameThread, [Weak, Body = Request.Body, Complete]() {
                    FString Error;
                    const int32 Status = Weak.IsValid() ? Weak->ReceiveGeometry(Body, Error) : 409;
                    auto Response = FHttpServerResponse::Create(Error, TEXT("text/plain"));
                    Response->Code = static_cast<EHttpServerResponseCodes>(Status);
                    Complete(MoveTemp(Response));
                });
                return true;
            }
            if (Request.Verb != EHttpServerRequestVerbs::VERB_GET)
            {
                auto Response =
                    FHttpServerResponse::Create(FString(TEXT("Method not allowed")), TEXT("text/plain"));
                Response->Code = EHttpServerResponseCodes::BadMethod;
                Complete(MoveTemp(Response));
                return true;
            }
            FString Relative = FGenericPlatformHttp::UrlDecode(Request.RelativePath.GetPath());
            Relative.RemoveFromStart(TEXT("/"));
            if (Relative.IsEmpty())
                Relative = TEXT("index.html");
            FString Filename = FPaths::ConvertRelativePathToFull(WebRoot / Relative);
            FPaths::CollapseRelativeDirectories(Filename);
            TArray<uint8> Bytes;
            if (!Filename.StartsWith(WebRoot + TEXT("/")) || !FFileHelper::LoadFileToArray(Bytes, *Filename))
            {
                auto Response = FHttpServerResponse::Create(FString(TEXT("Not found")), TEXT("text/plain"));
                Response->Code = EHttpServerResponseCodes::NotFound;
                Complete(MoveTemp(Response));
                return true;
            }
            const TMap<FString, FString> Types = {{TEXT("html"), TEXT("text/html; charset=utf-8")},
                                                  {TEXT("js"), TEXT("text/javascript; charset=utf-8")},
                                                  {TEXT("css"), TEXT("text/css; charset=utf-8")},
                                                  {TEXT("json"), TEXT("application/json")},
                                                  {TEXT("mp3"), TEXT("audio/mpeg")},
                                                  {TEXT("svg"), TEXT("image/svg+xml")},
                                                  {TEXT("png"), TEXT("image/png")},
                                                  {TEXT("jpg"), TEXT("image/jpeg")},
                                                  {TEXT("webp"), TEXT("image/webp")}};
            const FString *Type = Types.Find(FPaths::GetExtension(Filename).ToLower());
            auto Response =
                FHttpServerResponse::Create(MoveTemp(Bytes), Type ? *Type : TEXT("application/octet-stream"));
            Response->Headers.Add(TEXT("Cache-Control"), {TEXT("no-cache")});
            Complete(MoveTemp(Response));
            return true;
        }));
    FHttpServerModule::Get().StartAllListeners();
    IWebBrowserModule::Get();
    if (auto *GPU = IConsoleManager::Get().FindConsoleVariable(TEXT("r.CEFGPUAcceleration")))
        GPU->Set(0, ECVF_SetByCode);
    SAssignNew(Browser, SWebBrowser)
        .InitialURL(TEXT("about:blank"))
        .SupportsTransparency(true)
        .ShowControls(false)
        .ShowAddressBar(false)
        .ShowInitialThrobber(false)
        .BackgroundColor(FColor::Transparent)
        .OnConsoleMessage_Lambda([](const FString &Message, const FString &Source, int32 Line,
                                    EWebBrowserConsoleLogSeverity Severity) {
            UE_LOG(LogTemp, Display, TEXT("DistantStars UI: %s (%s:%d)"), *Message, *Source, Line);
        });
    Interface = NewObject<UDistantStarsInterface>(this);
    Interface->Experience = this;
    Browser->BindUObject(TEXT("distantstars"), Interface, true);
    GEngine->GameViewport->AddViewportWidgetContent(Browser.ToSharedRef(), 10);
    Browser->LoadURL(TEXT("http://127.0.0.1:18766/"));
}

void ADistantStarsExperience::CaptureMouse(bool bCapture)
{
    auto Player = GetWorld()->GetFirstPlayerController();
    if (!Player || !Browser)
        return;
    if (Player->PlayerInput)
        Player->PlayerInput->FlushPressedKeys();
    Player->bShowMouseCursor = !bCapture;
    Browser->SetVisibility(bCapture ? EVisibility::HitTestInvisible : EVisibility::Visible);
    if (bCapture)
        Player->SetInputMode(FInputModeGameOnly());
    else
        Player->SetInputMode(FInputModeGameAndUI()
                                 .SetWidgetToFocus(Browser)
                                 .SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock)
                                 .SetHideCursorDuringCapture(false));
}
void ADistantStarsExperience::UnloadScene()
{
    if (Scene)
    {
        Scene->Deactivate();
        Scene->OnPlayerAction.Clear();
        Scene->OnMouseCapture.Clear();
        Scene = nullptr;
    }
    if (Level)
    {
        Level->OnLevelShown.RemoveAll(this);
        Level->SetShouldBeVisible(false);
        Level->SetShouldBeLoaded(false);
        Level->SetIsRequestingUnloadAndRemoval(true);
        Level = nullptr;
    }
    CaptureMouse(false);
}
void ADistantStarsExperience::EnterScene(FName Id)
{
    const auto *Entry = Catalog ? Catalog->Levels.Find(Id) : nullptr;
    if (!Entry)
    {
        auto Event = MakeShared<FJsonObject>();
        Event->SetStringField(TEXT("type"), TEXT("error"));
        Event->SetStringField(TEXT("message"),
                              TEXT("Scene is absent from /Game/Scenes/Catalog: ") + Id.ToString());
        SendEvent(Event);
        return;
    }
    UnloadScene();
    SceneId = Id;
    ++Generation;
    bool bSuccess = false;
    Level = ULevelStreamingDynamic::LoadLevelInstanceBySoftObjectPtr(
        GetWorld(), *Entry, FVector::ZeroVector, FRotator::ZeroRotator, bSuccess,
        FString::Printf(TEXT("Scene_%u"), Generation));
    if (bSuccess && Level)
        Level->OnLevelShown.AddDynamic(this, &ADistantStarsExperience::SceneShown);
    else
    {
        auto Event = MakeShared<FJsonObject>();
        Event->SetStringField(TEXT("type"), TEXT("error"));
        Event->SetStringField(TEXT("message"), TEXT("Unable to stream scene: ") + Id.ToString());
        SendEvent(Event);
    }
}
void ADistantStarsExperience::SceneShown()
{
    if (!Level || !Level->GetLoadedLevel())
        return;
    for (auto Actor : Level->GetLoadedLevel()->Actors)
        if (auto Candidate = Cast<ANativeScene>(Actor))
        {
            Scene = Candidate;
            break;
        }
    if (!Scene)
    {
        auto Event = MakeShared<FJsonObject>();
        Event->SetStringField(TEXT("type"), TEXT("error"));
        Event->SetStringField(TEXT("message"), TEXT("Authored level needs a NativeScene actor"));
        SendEvent(Event);
        return;
    }
    Scene->OnMouseCapture.AddUObject(this, &ADistantStarsExperience::CaptureMouse);
    Scene->OnPlayerAction.AddLambda([this](FName Action, const TSharedPtr<FJsonObject> &Data) {
        Data->SetStringField(TEXT("type"), TEXT("player-action"));
        Data->SetStringField(TEXT("action"), Action.ToString());
        Data->SetStringField(TEXT("scene"), SceneId.ToString());
        SendEvent(Data.ToSharedRef());
    });
    auto Player = GetWorld()->GetFirstPlayerController();
    if (!Player)
        return;
    Scene->Activate(Player);
    auto Event = MakeShared<FJsonObject>();
    Event->SetStringField(TEXT("type"), TEXT("scene-ready"));
    Event->SetStringField(TEXT("scene"), SceneId.ToString());
    Event->SetNumberField(TEXT("generation"), Generation);
    SendEvent(Event);
}
void ADistantStarsExperience::Submit(const FString &Message)
{
    TSharedPtr<FJsonObject> Payload;
    if (Message.Len() > 1000000 ||
        !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Message), Payload) || !Payload)
        return;
    FString Type;
    if (!Payload->TryGetStringField(TEXT("type"), Type))
        return;
    if (Type == TEXT("hello"))
    {
        auto Event = MakeShared<FJsonObject>();
        Event->SetNumberField(TEXT("version"), 2);
        if (Payload->GetNumberField(TEXT("version")) != 2)
        {
            Event->SetStringField(TEXT("type"), TEXT("error"));
            Event->SetStringField(TEXT("message"), TEXT("界面与客户端版本不一致，请重新构建界面与客户端。"));
        }
        else
            Event->SetStringField(TEXT("type"), TEXT("ready"));
        SendEvent(Event);
        return;
    }
    if (Type == TEXT("enter-scene"))
    {
        EnterScene(FName(*Payload->GetStringField(TEXT("scene"))));
        return;
    }
#if WITH_DEV_AUTOMATION_TESTS
    if (Type == TEXT("capture"))
    {
        FScreenshotRequest::RequestScreenshot(FPaths::ProjectSavedDir() / TEXT("Screenshots/Native.png"),
                                              true, false);
        return;
    }
#endif
    if (!Scene)
        return;
    FString Target;
    if (Payload->TryGetStringField(TEXT("scene"), Target) && Target != SceneId.ToString())
        return;
    double Epoch;
    if (Payload->TryGetNumberField(TEXT("generation"), Epoch) && Epoch != Generation)
        return;
    Scene->HandleMessage(Payload);
}
int32 ADistantStarsExperience::ReceiveGeometry(const TArray<uint8> &Bytes, FString &Error)
{
    if (Bytes.Num() < 16 || Bytes.Num() > 64 * 1024 * 1024)
    {
        Error = TEXT("Invalid geometry packet size");
        return 400;
    }
    uint32 Header[4];
    FMemory::Memcpy(Header, Bytes.GetData(), 16);
    const uint64 Start = Align(uint64(16) + Header[2], uint64(4));
    if (Header[0] != 0x31475344 || Header[1] != 1 || Header[2] > 1024 * 1024 ||
        Start + Header[3] != uint64(Bytes.Num()))
    {
        Error = TEXT("Invalid DSG1 header");
        return 400;
    }
    FUTF8ToTCHAR Text(reinterpret_cast<const ANSICHAR *>(Bytes.GetData() + 16), Header[2]);
    TSharedPtr<FJsonObject> Metadata;
    if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(FString(Text.Length(), Text.Get())),
                                      Metadata) ||
        !Metadata)
    {
        Error = TEXT("Invalid geometry metadata");
        return 400;
    }
    double Epoch = 0;
    if (!Scene || !Metadata->TryGetNumberField(TEXT("generation"), Epoch) || Epoch != Generation)
        return 409;
    return Scene->ApplyGeometry(Metadata, MakeArrayView(Bytes.GetData() + Start, int32(Header[3])), Error)
               ? 200
               : 400;
}
void ADistantStarsExperience::SendEvent(const TSharedRef<FJsonObject> &Event)
{
    if (!Browser)
        return;
    FString Json;
    FJsonSerializer::Serialize(Event, TJsonWriterFactory<>::Create(&Json));
    Browser->ExecuteJavascript(TEXT("window.dispatchEvent(new CustomEvent('distant-stars-native',{detail:") +
                               Json + TEXT("}));"));
}
void ADistantStarsExperience::EndPlay(const EEndPlayReason::Type Reason)
{
    UnloadScene();
    if (Browser)
    {
        Browser->UnbindUObject(TEXT("distantstars"), Interface, true);
        if (GEngine && GEngine->GameViewport)
            GEngine->GameViewport->RemoveViewportWidgetContent(Browser.ToSharedRef());
        Browser.Reset();
    }
    if (Router)
        Router->UnregisterRequestPreprocessor(RequestHandler);
    Router.Reset();
    Super::EndPlay(Reason);
}
