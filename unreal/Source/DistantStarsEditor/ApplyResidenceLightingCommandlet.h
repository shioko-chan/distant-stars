#pragma once
#include "Commandlets/Commandlet.h"
#include "ApplyResidenceLightingCommandlet.generated.h"
UCLASS()
class UApplyResidenceLightingCommandlet : public UCommandlet
{
    GENERATED_BODY()
  public:
    UApplyResidenceLightingCommandlet();
    virtual int32 Main(const FString &Params) override;
};
