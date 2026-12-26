#include "ResidenceCat.h"
#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkinnedAssetCommon.h"
#include "Engine/World.h"

AResidenceCat::AResidenceCat()
{
    SetRootComponent(CreateDefaultSubobject<USceneComponent>(TEXT("Root")));
    Body = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Body"));
    Fur = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Fur"));
    for (auto Mesh : {Body, Fur})
    {
        Mesh->SetupAttachment(RootComponent);
        Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    }
}
void AResidenceCat::PostInitializeComponents()
{
    Super::PostInitializeComponents();
    // Loaded component properties are available now; override every authored LOD, not just CDO defaults.
    for (auto Mesh : {Body, Fur})
    {
        if (!Mesh || Mesh->GetNumLODs() == 0)
            continue;
        Mesh->SkinCacheUsage.Init(ESkinCacheUsage::Enabled, Mesh->GetNumLODs());
        // SkinCacheUsage has no setter; registration already created a proxy with the old values.
        Mesh->MarkRenderStateDirty();
        UE_LOG(LogTemp, Display, TEXT("DistantStars: cat %s compute skin cache %s (%d LODs)"),
               *Mesh->GetName(), Mesh->IsSkinCacheAllowed(0) ? TEXT("enabled") : TEXT("unavailable"),
               Mesh->GetNumLODs());
    }
}
void AResidenceCat::SetWalking(bool bWalking)
{
    if (bAnimationStarted && bMoving == bWalking)
        return;
    bAnimationStarted = true;
    bMoving = bWalking;
    Body->PlayAnimation(bWalking ? Walk : Idle, true);
    Fur->PlayAnimation(bWalking ? Walk : Idle, true);
}
void AResidenceCat::UpdateWander(float Delta)
{
    Pause -= Delta;
    FVector Position = GetActorLocation();
    if (!bHasGoal && Pause <= 0)
    {
        for (int32 I = 0; I < 24; ++I)
        {
            const FVector Candidate(FMath::FRandRange(WanderBounds.Min.X, WanderBounds.Max.X),
                                    FMath::FRandRange(WanderBounds.Min.Y, WanderBounds.Max.Y), Position.Z);
            if (FVector::Dist2D(Position, Candidate) < 60)
                continue;
            if (!GetWorld()->SweepTestByChannel(
                    Position + FVector(0, 0, 35), Candidate + FVector(0, 0, 35), FQuat::Identity, ECC_Pawn,
                    FCollisionShape::MakeSphere(34),
                    FCollisionQueryParams(SCENE_QUERY_STAT(CatWander), false, this)))
            {
                Goal = Candidate;
                bHasGoal = true;
                break;
            }
        }
        if (!bHasGoal)
            Pause = 1;
    }
    if (!bHasGoal)
    {
        SetWalking(false);
        return;
    }
    const FVector ToGoal = Goal - Position;
    // The imported cat faces native -X at zero actor yaw.
    const float Desired = ToGoal.Rotation().Yaw + 180;
    const float Turn = FMath::FindDeltaAngleDegrees(GetActorRotation().Yaw, Desired);
    SetActorRotation(
        FRotator(0, GetActorRotation().Yaw + FMath::Clamp(Turn, -Delta * 69.f, Delta * 69.f), 0));
    SetWalking(true);
    if (FMath::Abs(Turn) < 7)
    {
        const float Step = FMath::Min(ToGoal.Size(), Delta * WalkSpeed);
        SetActorLocation(Position + ToGoal.GetSafeNormal() * Step);
        if (ToGoal.Size() <= Step + .1)
        {
            bHasGoal = false;
            Pause = FMath::FRandRange(2.f, 6.f);
        }
    }
}
