#pragma once
#include "Commandlets/Commandlet.h"
#include "ApplyResidenceSurfacesCommandlet.generated.h"
UCLASS()
class UApplyResidenceSurfacesCommandlet : public UCommandlet
{
    GENERATED_BODY()
  public:
    UApplyResidenceSurfacesCommandlet();
    virtual int32 Main(const FString &Params) override;
};
