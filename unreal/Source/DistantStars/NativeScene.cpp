#include "NativeScene.h"
#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Dom/JsonObject.h"
#include "GameFramework/PlayerController.h"

ANativeScene::ANativeScene()
{
    PrimaryActorTick.bCanEverTick = true;
    PrimaryActorTick.bStartWithTickEnabled = false;
    SetRootComponent(CreateDefaultSubobject<USceneComponent>(TEXT("Root")));
    Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
    Camera->SetupAttachment(RootComponent);
    Camera->bConstrainAspectRatio = false;
}
void ANativeScene::Activate(APlayerController *Player)
{
    Controller = Player;
    SetActorTickEnabled(true);
    Controller->bAutoManageActiveCameraTarget = false;
    Controller->SetViewTarget(this);
    Controller->PlayerCameraManager->StopCameraFade();
}
void ANativeScene::Deactivate()
{
    OnMouseCapture.Broadcast(false);
    SetActorTickEnabled(false);
    if (Controller)
        Controller->UnPossess();
    Controller = nullptr;
}
void ANativeScene::Emit(FName Action, const TSharedPtr<FJsonObject> &Data)
{
    OnPlayerAction.Broadcast(Action, Data ? Data : MakeShared<FJsonObject>());
}

void ANativeScene::ReportPlayerAction(FName Action, FName Target)
{
    auto Data = MakeShared<FJsonObject>();
    Data->SetStringField(TEXT("target"), Target.ToString());
    Emit(Action, Data);
}
