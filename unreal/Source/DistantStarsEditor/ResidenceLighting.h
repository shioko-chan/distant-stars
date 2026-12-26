#pragma once
#include "CoreMinimal.h"
class UWorld;
// Shared by first import and the explicit lighting authoring commandlet.
bool ApplyResidenceLighting(UWorld *World, bool &bChanged, FString &Error);
