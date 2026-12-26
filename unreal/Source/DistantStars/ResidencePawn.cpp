#include "ResidencePawn.h"
#include "Components/InputComponent.h"
#include "Components/SphereComponent.h"
#include "GameFramework/Controller.h"
#include "GameFramework/FloatingPawnMovement.h"

AResidencePawn::AResidencePawn(const FObjectInitializer& ObjectInitializer)
    : Super(ObjectInitializer.DoNotCreateDefaultSubobject(ADefaultPawn::MeshComponentName))
{
    bAddDefaultMovementBindings = false;
    SetReplicates(false);
    GetCollisionComponent()->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
    GetCollisionComponent()->SetCollisionResponseToAllChannels(ECR_Ignore);
    GetCollisionComponent()->SetCollisionResponseToChannel(ECC_WorldStatic, ECR_Block);
    auto Movement = CastChecked<UFloatingPawnMovement>(GetMovementComponent());
    Movement->SetPlaneConstraintNormal(FVector::UpVector);
    Movement->SetPlaneConstraintEnabled(true);
    GetCollisionComponent()->SetSphereRadius(25);
    Movement->MaxSpeed = 180;
    Movement->SetPlaneConstraintOrigin(FVector(0, 0, 160));
    Movement->Acceleration = 2400;
    Movement->Deceleration = 2400;
}

void AResidencePawn::SetupPlayerInputComponent(UInputComponent* Input)
{
    Super::SetupPlayerInputComponent(Input);
    Input->BindAxis(TEXT("ResidenceForward"), this, &AResidencePawn::MoveForward);
    Input->BindAxis(TEXT("ResidenceRight"), this, &AResidencePawn::MoveRight);
    Input->BindAxis(TEXT("ResidenceLookRight"), this, &AResidencePawn::LookRight);
    Input->BindAxis(TEXT("ResidenceLookUp"), this, &AResidencePawn::LookUp);
    Input->BindKey(EKeys::Escape, IE_Pressed, this, &AResidencePawn::ReleaseMouse);
}

void AResidencePawn::MoveForward(float Value)
{
    if (bControlsEnabled && Controller)
        AddMovementInput(FRotator(0, Controller->GetControlRotation().Yaw, 0).Vector(),
                         FMath::Clamp(Value, -1.f, 1.f));
}

void AResidencePawn::MoveRight(float Value)
{
    if (bControlsEnabled && Controller)
        AddMovementInput(FRotationMatrix(FRotator(0, Controller->GetControlRotation().Yaw, 0))
                             .GetUnitAxis(EAxis::Y), FMath::Clamp(Value, -1.f, 1.f));
}

void AResidencePawn::LookRight(float Value)
{
    if (bControlsEnabled) AddControllerYawInput(Value);
}

void AResidencePawn::LookUp(float Value)
{
    if (bControlsEnabled) AddControllerPitchInput(Value);
}

void AResidencePawn::ReleaseMouse()
{
    if (bControlsEnabled) OnReleaseMouse.ExecuteIfBound();
}

void AResidencePawn::SetControlsEnabled(bool bEnabled)
{
    bControlsEnabled = bEnabled;
    ConsumeMovementInputVector();
    GetMovementComponent()->StopMovementImmediately();
    GetMovementComponent()->SetComponentTickEnabled(bEnabled);
}

