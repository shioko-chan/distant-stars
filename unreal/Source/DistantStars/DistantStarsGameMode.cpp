#include "DistantStarsGameMode.h"
#include "DistantStarsExperience.h"
#include "Engine/World.h"
#include "VisualReviewRunner.h"
#include "Misc/CommandLine.h"

ADistantStarsGameMode::ADistantStarsGameMode()
{
    DefaultPawnClass = nullptr;
}

void ADistantStarsGameMode::BeginPlay()
{
    Super::BeginPlay();
#if !UE_BUILD_SHIPPING
    FString ReviewLabel;
    if (FParse::Value(FCommandLine::Get(), TEXT("DSReview="), ReviewLabel))
    {
        GetWorld()->SpawnActor<AVisualReviewRunner>();
        return;
    }
#endif
    GetWorld()->SpawnActor<ADistantStarsExperience>();
}
