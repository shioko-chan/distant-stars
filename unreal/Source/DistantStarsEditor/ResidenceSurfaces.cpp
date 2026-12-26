#include "ResidenceSurfaces.h"
#include "Dom/JsonObject.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInstanceConstant.h"
#include "MeshDescription.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "StaticMeshAttributes.h"
#include "UObject/MetaData.h"
#include "UObject/Package.h"
#include "UObject/SavePackage.h"

namespace
{
bool Save(UObject *Object)
{
    FSavePackageArgs Args;
    Args.TopLevelFlags = RF_Public | RF_Standalone;
    const FString Filename = FPackageName::LongPackageNameToFilename(
        Object->GetOutermost()->GetName(), FPackageName::GetAssetPackageExtension());
    return UPackage::SavePackage(Object->GetOutermost(), Object, *Filename, Args);
}
TSharedPtr<FJsonObject> ReadJson(const FString &Path)
{
    FString Text;
    TSharedPtr<FJsonObject> Data;
    if (FFileHelper::LoadFileToString(Text, *Path))
        FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Data);
    return Data;
}
const TMap<FString, FString> Parents = {{TEXT("habitat-cap-inner-v9"), TEXT("M_HabitatCapInner")},
                                        {TEXT("habitat-hull-v1"), TEXT("M_HabitatHull")},
                                        {TEXT("city-park-v1"), TEXT("M_Park")},
                                        {TEXT("city-lake-v1"), TEXT("M_Lake")},
                                        {TEXT("city-farm-v2"), TEXT("M_Farm")},
                                        {TEXT("vertical-farm-v1"), TEXT("M_VerticalFarm")}};
} // namespace

bool ApplyResidenceSurfaces(FString &Error)
{
    const FString Root = FPaths::ProjectContentDir() / TEXT("SceneData");
    auto Data = ReadJson(Root / TEXT("surfaces.json"));
    auto Source = ReadJson(Root / TEXT("residence.json"));
    TArray<uint8> Bytes, Geometry;
    if (!Data || !Source || Data->GetNumberField(TEXT("version")) != 1 ||
        Data->GetStringField(TEXT("sourceCommit")) != Source->GetStringField(TEXT("sourceCommit")) ||
        !FFileHelper::LoadFileToArray(Bytes, *(Root / TEXT("surfaces.bin"))) ||
        !FFileHelper::LoadFileToArray(Geometry, *(Root / TEXT("residence.bin"))))
    {
        Error = TEXT("Missing or incompatible surface export. Run export-surfaces.mjs.");
        return false;
    }
    // Preflight every native mesh before touching any asset. Edited
    // topology/positions need manual authoring, not a destructive reimport. The
    // ordinary prepare command never calls this.
    TArray<UStaticMesh *> Meshes;
    for (const auto &Value : Data->GetArrayField(TEXT("meshes")))
    {
        auto Record = Value->AsObject();
        const int32 ID = Record->GetIntegerField(TEXT("id"));
        auto Mesh =
            LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/Residence/Meshes/SM_%03d"), ID));
        auto Description = Mesh ? Mesh->GetMeshDescription(0) : nullptr;
        auto Range = Record->GetObjectField(TEXT("patternEdge"));
        const int64 Count = Range->GetIntegerField(TEXT("count")),
                    Offset = Range->GetIntegerField(TEXT("offset"));
        const auto &Sources = Source->GetArrayField(TEXT("meshes"));
        if (!Description || !Sources.IsValidIndex(ID) || Offset < 0 || Count < 0 ||
            Offset + Count * sizeof(float) > static_cast<uint64>(Bytes.Num()) ||
            Description->Vertices().Num() != Count)
        {
            Error = FString::Printf(TEXT("Surface mesh %d topology or edge layout "
                                         "changed; preserved native asset."),
                                    ID);
            return false;
        }
        const auto Positions = Sources[ID]->AsObject()->GetObjectField(TEXT("positions"));
        const int64 PositionOffset = Positions->GetIntegerField(TEXT("offset"));
        if (PositionOffset < 0 ||
            PositionOffset + Count * 3 * sizeof(float) > static_cast<uint64>(Geometry.Num()))
        {
            Error = TEXT("Invalid source positions.");
            return false;
        }
        auto NativePositions = FStaticMeshAttributes(*Description).GetVertexPositions();
        for (auto Vertex : Description->Vertices().GetElementIDs())
        {
            const int32 Index = Vertex.GetValue();
            if (Index < 0 || Index >= Count)
            {
                Error = TEXT("Surface vertices were reindexed; preserved native asset.");
                return false;
            }
            float XYZ[3], Edge;
            FMemory::Memcpy(XYZ, Geometry.GetData() + PositionOffset + Index * 3 * sizeof(float),
                            sizeof(XYZ));
            FMemory::Memcpy(&Edge, Bytes.GetData() + Offset + Index * sizeof(float), sizeof(float));
            const FVector3f Expected(-XYZ[2] * 100.f, XYZ[0] * 100.f, XYZ[1] * 100.f);
            if (!NativePositions[Vertex].Equals(Expected, .5f) || !FMath::IsFinite(Edge) || Edge < 0 ||
                Edge > 1)
            {
                Error = FString::Printf(TEXT("Surface mesh %d geometry differs from "
                                             "source; preserved native asset."),
                                        ID);
                return false;
            }
        }
        Meshes.Add(Mesh);
    }
    int32 Changed = 0;
    for (const auto &Value : Data->GetArrayField(TEXT("materials")))
    {
        auto Record = Value->AsObject();
        const FString Pattern = Record->GetStringField(TEXT("pattern"));
        const auto Name = Parents.Find(Pattern);
        auto Parent =
            Name ? LoadObject<UMaterialInterface>(nullptr, *(TEXT("/Game/Materials/") + *Name)) : nullptr;
        auto Instance = LoadObject<UMaterialInstanceConstant>(
            nullptr,
            *FString::Printf(TEXT("/Game/Residence/Materials/MI_%03d"), Record->GetIntegerField(TEXT("id"))));
        if (!Parent || !Instance)
        {
            Error = TEXT("Missing native material for ") + Pattern;
            return false;
        }
        auto &Metadata = Instance->GetOutermost()->GetMetaData();
        if (Metadata.GetValue(Instance, TEXT("DistantStars.Pattern")) == Pattern)
            continue; // Preserve subsequent edits made to this authored material
                      // instance.
        Instance->SetParentEditorOnly(Parent);
        Metadata.SetValue(Instance, TEXT("DistantStars.Pattern"), *Pattern);
        Instance->PostEditChange();
        if (!Save(Instance))
        {
            Error = TEXT("Cannot save surface material.");
            return false;
        }
        Changed++;
    }
    int32 MeshIndex = 0;
    for (const auto &Value : Data->GetArrayField(TEXT("meshes")))
    {
        auto Record = Value->AsObject();
        auto Mesh = Meshes[MeshIndex++];
        auto &Metadata = Mesh->GetOutermost()->GetMetaData();
        const FString Revision = TEXT("uv1-fullprecision-v2:") + Data->GetStringField(TEXT("edgeSha256"));
        const bool bUpdateUV = Metadata.GetValue(Mesh, TEXT("DistantStars.SurfaceUV")) != Revision;
        // The original polar blob grid reverses the rectangular grid's winding.
        // Its parks/lakes faced out of the habitat and disappeared when
        // single-sided.
        const bool bFixFacing = Record->GetStringField(TEXT("name")).EndsWith(TEXT("-blob")) &&
                                Metadata.GetValue(Mesh, TEXT("DistantStars.InwardSurface")) != TEXT("1");
        if (!bUpdateUV && !bFixFacing)
            continue;
        auto Description = Mesh->GetMeshDescription(0);
        if (bUpdateUV)
        {
            auto UV = FStaticMeshAttributes(*Description).GetVertexInstanceUVs();
            // UV1 previously held generated lightmaps. Reserve it for edge distance,
            // move lightmaps to UV2.
            UV.SetNumChannels(3);
            const int32 Offset = Record->GetObjectField(TEXT("patternEdge"))->GetIntegerField(TEXT("offset"));
            for (auto Corner : Description->VertexInstances().GetElementIDs())
            {
                const int32 Index = Description->GetVertexInstanceVertex(Corner).GetValue();
                float Edge;
                FMemory::Memcpy(&Edge, Bytes.GetData() + Offset + Index * sizeof(float), sizeof(float));
                UV.Set(Corner, 1, FVector2f(Edge, 0));
            }
            auto &Settings = Mesh->GetSourceModel(0).BuildSettings;
            Settings.bUseFullPrecisionUVs = true;
            Settings.SrcLightmapIndex = 0;
            Settings.DstLightmapIndex = 2;
            Mesh->SetLightMapCoordinateIndex(2);
            // A 30 km disk has only ~520 triangles but an 18 m door opening.
            // Simplifying it offers no useful saving and can close the doorway. Keep
            // its exact silhouette.
            if (Record->GetStringField(TEXT("name")).Contains(TEXT("endcap")))
            {
                Mesh->SetNumSourceModels(1);
                Mesh->GetNaniteSettings().bEnabled = false;
            }
        }
        if (bFixFacing)
        {
            Description->ReverseAllPolygonFacing();
            auto Normals = FStaticMeshAttributes(*Description).GetVertexInstanceNormals();
            for (auto Corner : Description->VertexInstances().GetElementIDs())
                Normals[Corner] *= -1.f;
            Metadata.SetValue(Mesh, TEXT("DistantStars.InwardSurface"), TEXT("1"));
        }
        Mesh->CommitMeshDescription(0);
        Mesh->Build(false);
        Metadata.SetValue(Mesh, TEXT("DistantStars.SurfaceUV"), *Revision);
        Mesh->PostEditChange();
        if (!Save(Mesh))
        {
            Error = TEXT("Cannot save surface mesh.");
            return false;
        }
        Changed++;
    }
    UE_LOG(LogTemp, Display,
           TEXT("RESIDENCE_SURFACES: %d assets updated; %d meshes mapped by "
                "source geometry."),
           Changed, Meshes.Num());
    return true;
}
