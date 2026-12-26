#pragma once
#include "Commandlets/Commandlet.h"
#include "ImportResidenceCommandlet.generated.h"
UCLASS()
class UImportResidenceCommandlet : public UCommandlet
{
    GENERATED_BODY()
  public:
    UImportResidenceCommandlet();
    virtual int32 Main(const FString &Params) override;
};
