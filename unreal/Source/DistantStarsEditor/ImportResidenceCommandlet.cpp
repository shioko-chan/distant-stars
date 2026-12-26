#include "ImportResidenceCommandlet.h"
#include "ResidenceLighting.h"
#include "ResidenceSurfaces.h"
#include "Animation/AnimSequence.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Camera/CameraComponent.h"
#include "Components/BoxComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "Components/LocalFogVolumeComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/RectLightComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/SphereComponent.h"
#include "Curves/CurveFloat.h"
#include "Curves/CurveVector.h"
#include "Dom/JsonObject.h"
#include "Engine/DirectionalLight.h"
#include "Engine/PointLight.h"
#include "Engine/PostProcessVolume.h"
#include "Engine/RectLight.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/SkyLight.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture2D.h"
#include "Engine/TextureCube.h"
#include "FileHelpers.h"
#include "GameFramework/FloatingPawnMovement.h"
#include "HAL/FileManager.h"
#include "Materials/MaterialInstanceConstant.h"
#include "MeshDescription.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "NativeRenderer.h"
#include "NativeSceneAssets.h"
#include "OrbitalSky.h"
#include "ProceduralScene.h"
#include "ResidenceCat.h"
#include "ResidencePawn.h"
#include "ResidenceScene.h"
#include "SceneCatalog.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "StaticMeshAttributes.h"
#include "StaticMeshOperations.h"
#include "UObject/SavePackage.h"
using namespace DistantStars;

namespace
{
template <typename T> T *Asset(const FString &Path)
{
    if (FPackageName::DoesPackageExist(Path))
        if (auto Existing = LoadObject<T>(nullptr, *Path))
            return Existing;
    auto Object = NewObject<T>(CreatePackage(*Path), *FPackageName::GetLongPackageAssetName(Path),
                               RF_Public | RF_Standalone | RF_Transactional);
    FAssetRegistryModule::AssetCreated(Object);
    return Object;
}
void Save(UObject *Object)
{
    const FString Filename = FPackageName::LongPackageNameToFilename(
        Object->GetOutermost()->GetName(), FPackageName::GetAssetPackageExtension());
    IFileManager::Get().MakeDirectory(*FPaths::GetPath(Filename), true);
    FSavePackageArgs Args;
    Args.TopLevelFlags = RF_Public | RF_Standalone;
    checkf(UPackage::SavePackage(Object->GetOutermost(), Object, *Filename, Args), TEXT("Cannot save %s"),
           *Filename);
}
template <typename T> T *Component(AActor *Owner)
{
    auto C = NewObject<T>(Owner, NAME_None, RF_Transactional);
    Owner->AddInstanceComponent(C);
    if (Owner->GetRootComponent())
        C->SetupAttachment(Owner->GetRootComponent());
    else
        Owner->SetRootComponent(C);
    C->RegisterComponent();
    return C;
}
AActor *GeometryActor(UWorld *World, const FString &Label)
{
    auto Actor = World->SpawnActor<AActor>();
    Actor->SetActorLabel(Label);
    Actor->SetFolderPath(TEXT("Geometry"));
    return Actor;
}
void BuildMesh(UStaticMesh *Mesh, FMeshDescription Description, bool bNanite)
{
    Mesh->SetNumSourceModels(2);
    Mesh->GetSourceModel(0).BuildSettings.bRecomputeNormals = false;
    Mesh->GetSourceModel(0).BuildSettings.bRecomputeTangents = true;
    Mesh->GetSourceModel(0).BuildSettings.bGenerateLightmapUVs = true;
    Mesh->GetSourceModel(1).ReductionSettings.PercentTriangles = .5f;
    Mesh->GetSourceModel(1).ScreenSize.Default = .3f;
    Mesh->GetNaniteSettings().bEnabled = bNanite;
    Mesh->bGenerateMeshDistanceField = true;
    Mesh->CreateMeshDescription(0, MoveTemp(Description));
    Mesh->CommitMeshDescription(0);
    Mesh->Build(false);
    Mesh->PostEditChange();
    Save(Mesh);
}
} // namespace
namespace
{
FVector Vector(const TArray<TSharedPtr<FJsonValue>> &Values)
{
    return FVector(Values[0]->AsNumber(), Values[1]->AsNumber(), Values[2]->AsNumber());
}

template <typename T> TArray<T> ReadBuffer(const TArray<uint8> &Bytes, const TSharedPtr<FJsonObject> &Range)
{
    TArray<T> Values;
    const int64 Offset = static_cast<int64>(Range->GetNumberField(TEXT("offset")));
    const int64 Count = static_cast<int64>(Range->GetNumberField(TEXT("count")));
    if (Offset < 0 || Count < 0 || Offset > Bytes.Num() || Count > (Bytes.Num() - Offset) / sizeof(T))
        return Values;
    Values.SetNumUninitialized(Count);
    FMemory::Memcpy(Values.GetData(), Bytes.GetData() + Offset, Count * sizeof(T));
    return Values;
}
} // namespace

bool ImportGeometry(AResidenceScene *Owner, FString &Error)
{
    const FString Root = FPaths::ProjectContentDir() / TEXT("SceneData");
    FString Raw;
    TArray<uint8> Bytes;
    TSharedPtr<FJsonObject> Data;
    if (!FFileHelper::LoadFileToString(Raw, *(Root / TEXT("residence.json"))) ||
        !FFileHelper::LoadFileToArray(Bytes, *(Root / TEXT("residence.bin"))) ||
        !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Raw), Data) || !Data ||
        Data->GetNumberField(TEXT("version")) != 1)
    {
        Error = TEXT("Residence assets are missing or have an unsupported version.");
        return false;
    }
    TArray<UMaterialInstanceConstant *> Materials;
    TArray<bool> ShadowCasters;
    TMap<FString, UTexture2D *> Textures;
    FString SemanticRaw;
    TSharedPtr<FJsonObject> Semantics;
    if (!FFileHelper::LoadFileToString(SemanticRaw, *(Root / TEXT("material-semantics.json"))) ||
        !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(SemanticRaw), Semantics) || !Semantics ||
        Semantics->GetStringField(TEXT("sourceCommit")) != Data->GetStringField(TEXT("sourceCommit")))
    {
        Error = TEXT("Missing material authoring semantics; run export-surfaces.mjs.");
        return false;
    }
    for (const auto &Value : Semantics->GetArrayField(TEXT("materials")))
    {
        const auto Material = Value->AsObject();
        const bool bUnlit = Material->GetBoolField(TEXT("unlit"));
        const double Opacity = Material->GetNumberField(TEXT("opacity"));
        const TCHAR *BasePath = Opacity < 1 && bUnlit ? TEXT("/Game/Materials/M_SceneUnlitGlass.M_SceneUnlitGlass")
                                : Opacity < 1 ? TEXT("/Game/Materials/M_SceneGlass.M_SceneGlass")
                                : bUnlit    ? TEXT("/Game/Materials/M_SceneUnlit.M_SceneUnlit")
                                            : TEXT("/Game/Materials/M_SceneLit.M_SceneLit");
        auto Base = LoadObject<UMaterialInterface>(nullptr, BasePath);
        if (!Base)
        {
            Error = FString::Printf(TEXT("Missing material %s. Run asset preparation."), BasePath);
            return false;
        }
        const FString MaterialPath =
            FString::Printf(TEXT("/Game/Residence/Materials/MI_%03d"), Materials.Num());
        auto Instance = Asset<UMaterialInstanceConstant>(MaterialPath);
        Instance->SetParentEditorOnly(Base);
        Instance->BasePropertyOverrides.bOverride_TwoSided = true;
        Instance->BasePropertyOverrides.TwoSided = Material->GetIntegerField(TEXT("side")) == 2;
        const FVector Color = Vector(Material->GetArrayField(TEXT("color")));
        const FVector Emissive = Vector(Material->GetArrayField(TEXT("emissive")));
        Instance->SetVectorParameterValueEditorOnly(TEXT("Color"), FLinearColor(Color.X, Color.Y, Color.Z));
        Instance->SetVectorParameterValueEditorOnly(TEXT("Emission"),
                                                    FLinearColor(Emissive.X, Emissive.Y, Emissive.Z));
        Instance->SetScalarParameterValueEditorOnly(TEXT("Roughness"),
                                                    Material->GetNumberField(TEXT("roughness")));
        Instance->SetScalarParameterValueEditorOnly(TEXT("Metalness"),
                                                    Material->GetNumberField(TEXT("metalness")));
        Instance->SetScalarParameterValueEditorOnly(TEXT("Opacity"), Opacity);
        FString Projection;
        if (Material->TryGetStringField(TEXT("projection"), Projection))
        {
            Instance->SetScalarParameterValueEditorOnly(TEXT("Facade"), Projection == TEXT("facade") ? 1 : 0);
            Instance->SetScalarParameterValueEditorOnly(TEXT("Roof"), Projection == TEXT("roof") ? 1 : 0);
        }
        const auto &Repeat = Material->GetArrayField(TEXT("repeat"));
        const auto &Offset = Material->GetArrayField(TEXT("offset"));
        Instance->SetVectorParameterValueEditorOnly(
            TEXT("UVTransform"), FLinearColor(Repeat[0]->AsNumber(), Repeat[1]->AsNumber(),
                                              Offset[0]->AsNumber(), Offset[1]->AsNumber()));
        Instance->SetScalarParameterValueEditorOnly(TEXT("FlipY"),
                                                    Material->GetBoolField(TEXT("flipY")) ? 1.f : 0.f);
        const TMap<FString, FString> TextureSlots = {{TEXT("map"), TEXT("BaseTexture")},
                                                     {TEXT("normal"), TEXT("NormalTexture")},
                                                     {TEXT("roughnessMap"), TEXT("RoughnessTexture")},
                                                     {TEXT("metalnessMap"), TEXT("MetalnessTexture")},
                                                     {TEXT("emissiveMap"), TEXT("EmissionTexture")}};
        for (const auto &Slot : TextureSlots)
        {
            FString Filename;
            if (!Material->TryGetStringField(Slot.Key, Filename))
                continue;
            const FString Kind = Slot.Key == TEXT("normal") ? TEXT("normal")
                                 : (Slot.Key == TEXT("roughnessMap") || Slot.Key == TEXT("metalnessMap"))
                                     ? TEXT("linear")
                                     : TEXT("color");
            const FString TextureKey =
                FPaths::GetBaseFilename(Filename).Replace(TEXT("-"), TEXT("_")) + TEXT("_") + Kind;
            UTexture2D *&Texture = Textures.FindOrAdd(TextureKey);
            if (!Texture)
            {
                Texture =
                    LoadObject<UTexture2D>(nullptr, *(TEXT("/Game/Textures/Residence/T_") + TextureKey));
                if (!Texture)
                {
                    Error = TEXT("Missing cooked texture: ") + TextureKey + TEXT(". Run unreal:prepare.");
                    return false;
                }
                // Imported static meshes now carry cooked UV density for texture streaming.
                if (Texture->NeverStream)
                {
                    Texture->NeverStream = false;
                    Texture->PostEditChange();
                    Save(Texture);
                }
            }
            Instance->SetTextureParameterValueEditorOnly(*Slot.Value, Texture);
            Instance->SetScalarParameterValueEditorOnly(*(TEXT("Use") + Slot.Value), 1);
        }
        Instance->SetScalarParameterValueEditorOnly(TEXT("NormalStrength"),
                                                    Material->GetNumberField(TEXT("normalStrength")));
        Instance->PostEditChange();
        Save(Instance);
        Materials.Add(Instance);
        // Facades cover solid building shells; emissive signs and glazing need no shadow pass.
        ShadowCasters.Add(!bUnlit && Opacity >= 1 && Projection != TEXT("facade"));
    }

    TArray<UHierarchicalInstancedStaticMeshComponent *> Batches;
    for (const auto &Value : Data->GetArrayField(TEXT("meshes")))
    {
        const auto Source = Value->AsObject();
        const auto Positions = ReadBuffer<float>(Bytes, Source->GetObjectField(TEXT("positions")));
        const auto Indices = ReadBuffer<uint32>(Bytes, Source->GetObjectField(TEXT("indices")));
        const auto Normals = Source->HasTypedField<EJson::Object>(TEXT("normals"))
                                 ? ReadBuffer<float>(Bytes, Source->GetObjectField(TEXT("normals")))
                                 : TArray<float>();
        const auto UV = Source->HasTypedField<EJson::Object>(TEXT("uv"))
                            ? ReadBuffer<float>(Bytes, Source->GetObjectField(TEXT("uv")))
                            : TArray<float>();
        if (Positions.Num() % 3 || Indices.Num() % 3)
        {
            Error = TEXT("Invalid residence geometry layout.");
            return false;
        }
        FMeshDescription Description;
        FStaticMeshAttributes Attributes(Description);
        Attributes.Register();
        auto VertexPositions = Attributes.GetVertexPositions();
        auto VertexNormals = Attributes.GetVertexInstanceNormals();
        auto VertexUV = Attributes.GetVertexInstanceUVs();
        VertexUV.SetNumChannels(1);
        TArray<FVertexID> Vertices;
        for (int32 I = 0; I < Positions.Num(); I += 3)
        {
            const auto Vertex = Description.CreateVertex();
            VertexPositions[Vertex] =
                FVector3f(ToNative(FVector(Positions[I], Positions[I + 1], Positions[I + 2])));
            Vertices.Add(Vertex);
        }
        auto Mesh =
            Asset<UStaticMesh>(FString::Printf(TEXT("/Game/Residence/Meshes/SM_%03d"), Batches.Num()));
        Mesh->GetStaticMaterials().Empty();
        TArray<FPolygonGroupID> Groups;
        for (const auto &MaterialIndex : Source->GetArrayField(TEXT("materials")))
        {
            const auto Group = Description.CreatePolygonGroup();
            const FName Slot(*FString::Printf(TEXT("Material_%d"), Groups.Num()));
            Attributes.GetPolygonGroupMaterialSlotNames()[Group] = Slot;
            Groups.Add(Group);
            const int32 Index = static_cast<int32>(MaterialIndex->AsNumber());
            if (!Materials.IsValidIndex(Index))
            {
                Error = TEXT("Invalid residence material index.");
                return false;
            }
            Mesh->GetStaticMaterials().Add(FStaticMaterial(Materials[Index], Slot));
        }
        const auto &Ranges = Source->GetArrayField(TEXT("groups"));
        for (int32 I = 0; I < Indices.Num(); I += 3)
        {
            int32 GroupIndex = 0;
            for (const auto &RangeValue : Ranges)
            {
                const auto Range = RangeValue->AsObject();
                const int32 Start = static_cast<int32>(Range->GetNumberField(TEXT("start")));
                if (I >= Start && I < Start + Range->GetNumberField(TEXT("count")))
                    GroupIndex = static_cast<int32>(Range->GetNumberField(TEXT("materialIndex")));
            }
            if (!Groups.IsValidIndex(GroupIndex))
            {
                Error = TEXT("Invalid residence geometry group.");
                return false;
            }
            TArray<FVertexInstanceID, TFixedAllocator<3>> Corners;
            // Coordinate reflection converts the source CCW faces to Unreal clockwise faces.
            for (int32 K : {0, 1, 2})
            {
                const uint32 Index = Indices[I + K];
                if (!Vertices.IsValidIndex(Index))
                {
                    Error = TEXT("Invalid residence vertex index.");
                    return false;
                }
                const auto Corner = Description.CreateVertexInstance(Vertices[Index]);
                if (Normals.Num() == Positions.Num())
                    VertexNormals[Corner] = FVector3f(ToNative(
                        FVector(Normals[Index * 3], Normals[Index * 3 + 1], Normals[Index * 3 + 2]), 1));
                else
                    VertexNormals[Corner] = FVector3f::UpVector;
                if (UV.IsValidIndex(Index * 2 + 1))
                    VertexUV.Set(Corner, 0, FVector2f(UV[Index * 2], UV[Index * 2 + 1]));
                Corners.Add(Corner);
            }
            Description.CreateTriangle(Groups[GroupIndex], Corners);
        }
        FStaticMeshOperations::ComputeTriangleTangentsAndNormals(Description);
        FStaticMeshOperations::ComputeTangentsAndNormals(Description, EComputeNTBsFlags::Tangents |
                                                                          EComputeNTBsFlags::UseMikkTSpace);
        bool bOpaque = true, bCastShadow = false;
        for (const auto &MaterialIndex : Source->GetArrayField(TEXT("materials")))
        {
            const int32 Index = static_cast<int32>(MaterialIndex->AsNumber());
            bOpaque &= Materials[Index]->GetBlendMode() == BLEND_Opaque;
            bCastShadow |= ShadowCasters[Index];
        }
        BuildMesh(Mesh, MoveTemp(Description), bOpaque && Indices.Num() > 1536);
        auto Batch = Component<UHierarchicalInstancedStaticMeshComponent>(
            GeometryActor(Owner->GetWorld(), FString::Printf(TEXT("Static mesh %03d"), Batches.Num())));
        Batch->SetStaticMesh(Mesh);
        Batch->SetMobility(EComponentMobility::Static);
        Batch->SetCastShadow(bCastShadow);
        Batch->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Batch->SetCanEverAffectNavigation(false);
        Batch->bAutoRebuildTreeOnInstanceChanges = false;
        Batch->NumCustomDataFloats = 6;
        Batches.Add(Batch);
    }
    // Traffic shares cube geometry/materials with fixed rail infrastructure in the v1 export.
    // Split moving instances into ISMs: rebuilding a city HISM tree every frame is unnecessary.
    TMap<int32, UInstancedStaticMeshComponent *> MovingBatches;
    int32 Count = 0;
    for (const auto &Value : Data->GetArrayField(TEXT("instances")))
    {
        const auto Instance = Value->AsObject();
        const int32 Index = static_cast<int32>(Instance->GetNumberField(TEXT("mesh")));
        if (!Batches.IsValidIndex(Index))
        {
            Error = TEXT("Invalid residence instance index.");
            return false;
        }
        FString Motion;
        const bool bMoving = Instance->TryGetStringField(TEXT("motion"), Motion);
        UInstancedStaticMeshComponent *Batch = Batches[Index];
        if (bMoving)
        {
            auto *&Moving = MovingBatches.FindOrAdd(Index);
            if (!Moving)
            {
                Moving = Component<UInstancedStaticMeshComponent>(
                    GeometryActor(Owner->GetWorld(), TEXT("Moving traffic")));
                Moving->SetStaticMesh(Batch->GetStaticMesh());
                Moving->SetCastShadow(Batch->CastShadow);
                Moving->SetMobility(EComponentMobility::Movable);
                Moving->SetCollisionEnabled(ECollisionEnabled::NoCollision);
                Moving->SetCanEverAffectNavigation(false);
                Moving->NumCustomDataFloats = 6;
            }
            Batch = Moving;
        }
        const auto &Rotation = Instance->GetArrayField(TEXT("rotation"));
        const FVector Scale = Vector(Instance->GetArrayField(TEXT("scale")));
        const FQuat Quaternion(Rotation[2]->AsNumber(), -Rotation[0]->AsNumber(), -Rotation[1]->AsNumber(),
                               Rotation[3]->AsNumber());
        const int32 NativeIndex = Batch->AddInstance(
            FTransform(Quaternion, ToNative(Vector(Instance->GetArrayField(TEXT("position")))),
                       FVector(Scale.Z, Scale.X, Scale.Y)));
        const auto &Tint = Instance->GetArrayField(TEXT("color"));
        for (int32 Channel = 0; Channel < 3; Channel++)
            Batch->SetCustomDataValue(NativeIndex, Channel, Tint[Channel]->AsNumber(), false);
        Batch->SetCustomDataValue(NativeIndex, 3, Scale.Z, false);
        Batch->SetCustomDataValue(NativeIndex, 4, Scale.X, false);
        Batch->SetCustomDataValue(NativeIndex, 5, Scale.Y, false);
        if (bMoving)
        {
            FTrafficBinding Binding;
            Binding.Group = FName(*Motion);
            Binding.MotionIndex = Instance->GetNumberField(TEXT("motionIndex"));
            Binding.Mesh = Batch;
            Binding.InstanceIndex = NativeIndex;
            Owner->TrafficBindings.Add(Binding);
        }
        Count++;
    }
    for (auto Batch : Batches)
    {
        Batch->BuildTreeIfOutdated(false, true);
        Batch->bAutoRebuildTreeOnInstanceChanges = true;
    }
    UE_LOG(LogTemp, Display,
           TEXT("DistantStars: imported %d native residence mesh batches and %d "
                "instances"),
           Batches.Num(), Count);
    return ApplyResidenceSurfaces(Error);
}

TSharedPtr<FJsonObject> Json(const FString &Filename)
{
    FString Text;
    TSharedPtr<FJsonObject> Result;
    check(FFileHelper::LoadFileToString(Text, *Filename));
    check(FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Result));
    return Result;
}
UResidenceTrafficAsset *ImportTraffic()
{
    const auto Data = Json(FPaths::ProjectContentDir() / TEXT("SceneData/traffic.json"));
    auto Result = Asset<UResidenceTrafficAsset>(TEXT("/Game/Residence/Traffic"));
    Result->Trains.Empty();
    Result->Flyers.Empty();
    Result->Routes.Empty();
    const auto Line = [](const TSharedPtr<FJsonObject> &O) {
        FTrafficLine L;
        L.Ring = O->GetStringField(TEXT("direction")) == TEXT("ring");
        L.At = O->GetNumberField(TEXT("at"));
        return L;
    };
    for (const auto &V : Data->GetArrayField(TEXT("trains")))
    {
        auto O = V->AsObject();
        auto Table = O->GetObjectField(TEXT("table"));
        FTrafficTrain T;
        T.Line = Line(O->GetObjectField(TEXT("line")));
        T.Offset = O->GetNumberField(TEXT("offset"));
        T.Period = Table->GetNumberField(TEXT("period"));
        T.Loop = Table->GetNumberField(TEXT("loop"));
        for (const auto &RV : Table->GetArrayField(TEXT("runs")))
        {
            auto R = RV->AsObject();
            FTrafficRun Run;
            const FString Kind = R->GetStringField(TEXT("kind"));
            Run.Kind = Kind == TEXT("run") ? 1 : Kind == TEXT("terminal") ? 2 : 0;
            Run.Start = R->GetNumberField(TEXT("start"));
            Run.From = R->GetNumberField(TEXT("from"));
            Run.To = R->GetNumberField(TEXT("to"));
            Run.Duration = R->GetNumberField(TEXT("duration"));
            Run.Before = R->GetNumberField(TEXT("before"));
            Run.After = R->GetNumberField(TEXT("after"));
            T.Runs.Add(Run);
        }
        Result->Trains.Add(T);
    }
    for (const auto &V : Data->GetArrayField(TEXT("flyers")))
    {
        auto O = V->AsObject();
        auto L = O->GetObjectField(TEXT("lane"));
        FTrafficFlyer F;
        F.Line = Line(L->GetObjectField(TEXT("line")));
        F.Direction = L->GetNumberField(TEXT("direction"));
        F.Offset = L->GetNumberField(TEXT("offset"));
        F.Height = L->GetNumberField(TEXT("height"));
        F.Speed = O->GetNumberField(TEXT("speed"));
        F.Phase = O->GetNumberField(TEXT("phase"));
        F.Weave = O->GetNumberField(TEXT("weave"));
        F.Jitter = O->GetNumberField(TEXT("jitter"));
        F.Size = O->GetNumberField(TEXT("size"));
        Result->Flyers.Add(F);
    }
    for (const auto &V : Data->GetArrayField(TEXT("routes")))
    {
        auto O = V->AsObject();
        FTrafficRoute R;
        R.Period = O->GetNumberField(TEXT("period"));
        for (const auto &KV : O->GetArrayField(TEXT("keyframes")))
        {
            auto K = KV->AsObject();
            FTrafficKeyframe F;
            F.Time = K->GetNumberField(TEXT("time"));
            F.Arc = K->GetNumberField(TEXT("arc"));
            F.Height = K->GetNumberField(TEXT("height"));
            F.Axial = K->GetNumberField(TEXT("axial"));
            F.Heading = K->GetNumberField(TEXT("heading"));
            R.Frames.Add(F);
        }
        Result->Routes.Add(R);
    }
    Save(Result);
    return Result;
}

UStaticMesh *ImportSphere()
{
    auto Mesh = Asset<UStaticMesh>(TEXT("/Game/Residence/Meshes/SM_OrbitalSphere"));
    FMeshDescription D;
    FStaticMeshAttributes A(D);
    A.Register();
    auto P = A.GetVertexPositions();
    auto N = A.GetVertexInstanceNormals();
    auto UV = A.GetVertexInstanceUVs();
    UV.SetNumChannels(1);
    auto Group = D.CreatePolygonGroup();
    A.GetPolygonGroupMaterialSlotNames()[Group] = TEXT("Surface");
    Mesh->GetStaticMaterials().Empty();
    Mesh->GetStaticMaterials().Add(FStaticMaterial(nullptr, TEXT("Surface")));
    constexpr int32 W = 128, H = 64;
    TArray<FVertexID> Vertices;
    TArray<FVector3f> Normals;
    for (int32 Y = 0; Y <= H; ++Y)
        for (int32 X = 0; X <= W; ++X)
        {
            const double Lat = (.5 - double(Y) / H) * PI, Lon = (double(X) / W - .5) * 2 * PI;
            const FVector3f Point(ToNative(FVector(FMath::Cos(Lat) * FMath::Cos(Lon), FMath::Sin(Lat),
                                                   -FMath::Cos(Lat) * FMath::Sin(Lon)),
                                           1));
            const auto V = D.CreateVertex();
            P[V] = Point;
            Vertices.Add(V);
            Normals.Add(Point);
        }
    for (int32 Y = 0; Y < H; ++Y)
        for (int32 X = 0; X < W; ++X)
        {
            const int32 I = Y * (W + 1) + X;
            for (const FIntVector Tri :
                 {FIntVector(I, I + W + 1, I + 1), FIntVector(I + 1, I + W + 1, I + W + 2)})
            {
                TArray<FVertexInstanceID, TFixedAllocator<3>> Corners;
                for (int32 K = 0; K < 3; ++K)
                {
                    const int32 V = Tri[K];
                    const auto C = D.CreateVertexInstance(Vertices[V]);
                    N[C] = Normals[V];
                    UV.Set(C, 0, FVector2f(float(V % (W + 1)) / W, float(V / (W + 1)) / H));
                    Corners.Add(C);
                }
                D.CreateTriangle(Group, Corners);
            }
        }
    BuildMesh(Mesh, MoveTemp(D), false);
    return Mesh;
}

void ImportLights(UWorld *World, bool bResidence, AProceduralScene *Procedural, AOrbitalSky *Orbital)
{
    if (bResidence)
    {
        bool bChanged = false;
        FString Error;
        checkf(ApplyResidenceLighting(World, bChanged, Error), TEXT("%s"), *Error);
        return;
    }
    auto Sun = World->SpawnActor<ADirectionalLight>();
    Sun->SetActorLabel(TEXT("Sunlight"));
    Sun->SetFolderPath(TEXT("Lighting"));
    auto Directional = Cast<UDirectionalLightComponent>(Sun->GetLightComponent());
    Directional->SetMobility(EComponentMobility::Movable);
    Sun->SetActorRotation(FRotator(-32, -25, 0));
    Directional->SetIntensity(3);
    auto Sky = World->SpawnActor<ASkyLight>();
    Sky->SetFolderPath(TEXT("Lighting"));
    Sky->SetActorLabel(TEXT("Ambient sky"));
    auto Ambient = Sky->GetLightComponent();
    Ambient->SetMobility(EComponentMobility::Movable);
    Ambient->SourceType = SLS_SpecifiedCubemap;
    Ambient->SetCubemap(
        LoadObject<UTextureCube>(nullptr, TEXT("/Engine/MapTemplates/Sky/DaylightAmbientCubemap")));
    Ambient->SetIntensity(1.2f);
    Ambient->bLowerHemisphereIsBlack = false;
    auto Post = World->SpawnActor<APostProcessVolume>();
    Post->bUnbound = true;
    Post->SetFolderPath(TEXT("Lighting"));
    auto &Settings = Post->Settings;
    Settings.bOverride_AutoExposureMethod = true;
    Settings.AutoExposureMethod = EAutoExposureMethod::AEM_Manual;
    Settings.bOverride_AutoExposureApplyPhysicalCameraExposure = true;
    Settings.AutoExposureApplyPhysicalCameraExposure = false;
    Settings.bOverride_AutoExposureBias = true;
    Settings.AutoExposureBias = 0;
    Settings.bOverride_BloomIntensity = true;
    Settings.BloomIntensity = .25;
    if (Procedural && Procedural->bCentralStar)
    {
        Sun->Destroy();
        auto Star = World->SpawnActor<APointLight>();
        Star->SetFolderPath(TEXT("Lighting"));
        Star->SetActorLabel(TEXT("Central star"));
        auto L = Cast<UPointLightComponent>(Star->GetLightComponent());
        L->SetMobility(EComponentMobility::Movable);
        L->SetIntensityUnits(ELightUnits::Candelas);
        L->SetIntensity(2500);
        L->SetAttenuationRadius(10000);
        L->SetSourceRadius(340);
        L->SetCastShadows(false);
        Procedural->StarLight = Star;
    }
}

void ImportRoom(AResidenceScene *Scene, const TSharedPtr<FJsonObject> &Data)
{
    auto World = Scene->GetWorld();
    const auto Room = Data->GetObjectField(TEXT("room"));
    const auto Bounds = Room->GetObjectField(TEXT("bounds"));
    const FVector Start = ToNative(Vector(Room->GetArrayField(TEXT("position"))));
    Scene->PlayerPawn = World->SpawnActor<AResidencePawn>(Start, FRotator::ZeroRotator);
    Scene->PlayerPawn->SetActorLabel(TEXT("Residence player"));
    Scene->Camera->SetWorldLocationAndRotation(Start, (ToNative(FVector(0, 2.2, -30)) - Start).Rotation());
    // Preserve the old 52-degree vertical view while authoring with UE's horizontal FOV.
    Scene->Camera->SetAspectRatio(16.f / 9.f);
    Scene->Camera->SetFieldOfView(
        FMath::RadiansToDegrees(2 * FMath::Atan(FMath::Tan(FMath::DegreesToRadians(26.f)) * 16.f / 9.f)));
    Scene->Camera->bOverrideAspectRatioAxisConstraint = true;
    Scene->Camera->AspectRatioAxisConstraint = AspectRatio_MaintainYFOV;
    const auto Box = [World](double X0, double X1, double Z0, double Z1, const FString &Label) {
        auto Actor = GeometryActor(World, Label);
        Actor->SetFolderPath(TEXT("Collision"));
        auto Shape = Component<UBoxComponent>(Actor);
        Shape->SetMobility(EComponentMobility::Static);
        Shape->SetBoxExtent(FVector((Z1 - Z0) * 50, (X1 - X0) * 50, 150));
        Shape->SetWorldLocation(ToNative(FVector((X0 + X1) * .5, 1.5, (Z0 + Z1) * .5)));
        Shape->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
        Shape->SetCollisionObjectType(ECC_WorldStatic);
        Shape->SetCollisionResponseToAllChannels(ECR_Ignore);
        Shape->SetCollisionResponseToChannel(ECC_Pawn, ECR_Block);
    };
    int32 Index = 0;
    for (auto Value : Room->GetArrayField(TEXT("obstacles")))
    {
        auto B = Value->AsObject();
        Box(B->GetNumberField(TEXT("x0")), B->GetNumberField(TEXT("x1")), B->GetNumberField(TEXT("z0")),
            B->GetNumberField(TEXT("z1")), FString::Printf(TEXT("Furniture collision %d"), ++Index));
    }
    const double X0 = Bounds->GetNumberField(TEXT("x0")), X1 = Bounds->GetNumberField(TEXT("x1")),
                 Z0 = Bounds->GetNumberField(TEXT("z0")), Z1 = Bounds->GetNumberField(TEXT("z1"));
    Box(X0 - .5, X0 - .25, Z0 - 1, Z1 + 1, TEXT("Left boundary"));
    Box(X1 + .25, X1 + .5, Z0 - 1, Z1 + 1, TEXT("Right boundary"));
    Box(X0 - 1, X1 + 1, Z0 - .5, Z0 - .25, TEXT("Front boundary"));
    Box(X0 - 1, X1 + 1, Z1 + .25, Z1 + .5, TEXT("Back boundary"));
    const auto CatData = Data->GetObjectField(TEXT("cat"));
    auto Cat = World->SpawnActor<AResidenceCat>();
    Scene->Companion = Cat;
    Cat->SetActorLabel(TEXT("Companion"));
    Cat->SetActorRotation(FRotator(0, 180, 0));
    Cat->SetActorLocation(ToNative(Vector(CatData->GetArrayField(TEXT("position")))));
    // Native X reverses source Z, so construct the axis-aligned box from both corners.
    Cat->WanderBounds = FBox(ForceInit);
    Cat->WanderBounds += ToNative(FVector(-4, 0, -7.7));
    Cat->WanderBounds += ToNative(FVector(4, 0, -1.9));
    Cat->WalkSpeed = CatData->GetNumberField(TEXT("speed")) * 100;
    Cat->Body->SetSkeletalMeshAsset(
        LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Cat/cat/SkeletalMeshes/Object_7")));
    Cat->Fur->SetSkeletalMeshAsset(
        LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Cat/cat/SkeletalMeshes/Object_8")));
    Cat->Idle = LoadObject<UAnimSequence>(nullptr, TEXT("/Game/Cat/cat/SkeletalMeshes/catIdle"));
    Cat->Walk = LoadObject<UAnimSequence>(nullptr, TEXT("/Game/Cat/cat/SkeletalMeshes/catWalk"));
    check(Cat->Body->GetSkeletalMeshAsset() && Cat->Fur->GetSkeletalMeshAsset() && Cat->Idle && Cat->Walk);
    for (auto Mesh : {Cat->Body, Cat->Fur})
    {
        Mesh->SetRelativeRotation(FRotator(0, 90, 0));
        Mesh->SetRelativeScale3D(FVector(CatData->GetNumberField(TEXT("scale"))));
    }
    Scene->ArrivalPosition = Asset<UCurveVector>(TEXT("/Game/Residence/Arrival/Position"));
    Scene->ArrivalTarget = Asset<UCurveVector>(TEXT("/Game/Residence/Arrival/Target"));
    Scene->ArrivalFade = Asset<UCurveFloat>(TEXT("/Game/Residence/Arrival/Fade"));
    for (auto Curve : {Scene->ArrivalPosition.Get(), Scene->ArrivalTarget.Get()})
        for (auto &Axis : Curve->FloatCurves)
            Axis.Reset();
    Scene->ArrivalFade->FloatCurve.Reset();
    for (auto Value : Data->GetArrayField(TEXT("arrival")))
    {
        auto Frame = Value->AsObject();
        const float Time = Frame->GetNumberField(TEXT("time"));
        const FVector Position = ToNative(Vector(Frame->GetArrayField(TEXT("cameraPosition")))),
                      Target = ToNative(Vector(Frame->GetArrayField(TEXT("cameraTarget"))));
        for (int32 Axis = 0; Axis < 3; ++Axis)
        {
            auto &P = Scene->ArrivalPosition->FloatCurves[Axis];
            P.SetKeyInterpMode(P.AddKey(Time, Position[Axis]), RCIM_Linear);
            auto &T = Scene->ArrivalTarget->FloatCurves[Axis];
            T.SetKeyInterpMode(T.AddKey(Time, Target[Axis]), RCIM_Linear);
        }
        auto &Fade = Scene->ArrivalFade->FloatCurve;
        Fade.SetKeyInterpMode(Fade.AddKey(Time, Frame->GetNumberField(TEXT("screenBlend"))), RCIM_Linear);
        Scene->ArrivalDuration = Time;
        Scene->CatLanding =
            FTransform(FRotator(0, -FMath::RadiansToDegrees(Frame->GetNumberField(TEXT("catYaw"))), 0),
                       ToNative(Vector(Frame->GetArrayField(TEXT("catPosition")))));
    }
    Save(Scene->ArrivalPosition.Get());
    Save(Scene->ArrivalTarget.Get());
    Save(Scene->ArrivalFade.Get());
}

void ImportSky(AResidenceScene *Scene, const TSharedPtr<FJsonObject> &Data)
{
    auto Sky = Scene->GetWorld()->SpawnActor<AOrbitalSky>();
    Scene->Sky = Sky;
    Sky->SetActorLabel(TEXT("Orbital sky"));
    Sky->SetFolderPath(TEXT("Sky"));
    Sky->EarthKm = Vector(Data->GetArrayField(TEXT("earth")));
    Sky->OrbitPeriod = Data->GetNumberField(TEXT("period"));
    Sky->HabitatAngularSpeed = Data->GetNumberField(TEXT("angularSpeed"));
    auto Sphere = ImportSphere();
    for (auto Value : Data->GetArrayField(TEXT("sky")))
    {
        auto O = Value->AsObject();
        FString Name = O->GetStringField(TEXT("id"));
        Name.RemoveFromStart(TEXT("sky:"));
        auto Mesh = Component<UStaticMeshComponent>(Sky);
        Mesh->SetStaticMesh(Sphere);
        Mesh->SetCastShadow(false);
        Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Mesh->bAffectDistanceFieldLighting = false;
        Mesh->SetCanEverAffectNavigation(false);
        FString Material = Name == TEXT("earth")          ? TEXT("M_Earth")
                           : Name == TEXT("earth-clouds") ? TEXT("M_Clouds")
                           : Name == TEXT("sun")          ? TEXT("M_Sun")
                           : Name == TEXT("background")   ? TEXT("M_Backdrop")
                                                          : TEXT("M_SceneLit");
        auto MI = Asset<UMaterialInstanceConstant>(TEXT("/Game/Residence/Sky/MI_") +
                                                   Name.Replace(TEXT("-"), TEXT("_")));
        MI->SetParentEditorOnly(
            LoadObject<UMaterialInterface>(nullptr, *(TEXT("/Game/Materials/") + Material)));
        MI->SetVectorParameterValueEditorOnly(
            TEXT("Color"), FLinearColor::FromSRGBColor(FColor::FromHex(O->GetStringField(TEXT("color")))));
        MI->SetScalarParameterValueEditorOnly(TEXT("Roughness"), .85f);
        FString Texture;
        if (Material == TEXT("M_SceneLit") && O->TryGetStringField(TEXT("texture"), Texture))
        {
            auto Image = LoadObject<UTexture2D>(
                nullptr, *(TEXT("/Game/Textures/Solar/T_") + FPaths::GetBaseFilename(Texture)));
            check(Image);
            MI->SetTextureParameterValueEditorOnly(TEXT("BaseTexture"), Image);
            MI->SetScalarParameterValueEditorOnly(TEXT("UseBaseTexture"), 1);
        }
        MI->PostEditChange();
        Save(MI);
        Mesh->SetMaterial(0, MI);
        if (Name == TEXT("background"))
        {
            Mesh->SetRelativeScale3D(FVector(2.e10));
            continue;
        }
        FOrbitalBody Body;
        Body.Name = *Name;
        Body.RadiusKm = O->GetNumberField(TEXT("radius"));
        Body.Mesh = Mesh;
        Body.bStationary = Name == TEXT("earth") || Name == TEXT("earth-clouds");
        Body.bMoon = Name == TEXT("moon");
        Body.PositionKm = Vector(O->GetArrayField(TEXT("position"))) -
                          (Body.bStationary ? FVector::ZeroVector : Sky->EarthKm);
        if (Name == TEXT("earth"))
            Sky->Atmosphere->BottomRadius = Body.RadiusKm;
        Sky->Bodies.Add(Body);
    }
    Sky->Atmosphere->AtmosphereHeight = 100;
    Sky->Atmosphere->SetRelativeLocation(ToNative(Sky->EarthKm, 100000));
    auto Haze = Component<ULocalFogVolumeComponent>(Sky);
    Haze->SetRelativeLocation(ToNative(FVector(0, 15000, 12000)));
    Haze->SetRelativeScale3D(FVector(18000. * 100 / ULocalFogVolumeComponent::GetBaseVolumeSize()));
    Haze->RadialFogExtinction = .6f;
    Haze->HeightFogExtinction = 0;
    Haze->FogAlbedo = FLinearColor(.42, .52, .65);
    ImportLights(Scene->GetWorld(), true, nullptr, Sky);
    Sky->Update(0);
}

UImportResidenceCommandlet::UImportResidenceCommandlet()
{
    IsClient = false;
    IsServer = false;
    IsEditor = true;
    LogToConsole = true;
}
int32 UImportResidenceCommandlet::Main(const FString &Params)
{
    // Migration seeds missing assets only. Authored levels are never regenerated on prepare.
    const FString ResidencePath = TEXT("/Game/Maps/Residence");
    if (!FPackageName::DoesPackageExist(ResidencePath))
    {
        const FString Authoring = FPaths::ProjectContentDir() / TEXT("SceneData/authoring.json");
        if (!FPaths::FileExists(Authoring))
        {
            UE_LOG(LogTemp, Error, TEXT("Missing %s; run unreal:import-residence"), *Authoring);
            return 1;
        }
        auto Data = Json(Authoring);
        auto World = UEditorLoadingAndSavingUtils::NewBlankMap(false);
        check(World);
        auto Scene = World->SpawnActor<AResidenceScene>();
        Scene->SetActorLabel(TEXT("Residence scene"));
        FString Error;
        if (!ImportGeometry(Scene, Error))
        {
            UE_LOG(LogTemp, Error, TEXT("Residence import: %s"), *Error);
            return 1;
        }
        Scene->TrafficAsset = ImportTraffic();
        ImportRoom(Scene, Data);
        ImportSky(Scene, Data);
        if (!UEditorLoadingAndSavingUtils::SaveMap(World, ResidencePath))
            return 1;
        UE_LOG(LogTemp, Display, TEXT("Saved native residence level with %d animated instances"),
               Scene->TrafficBindings.Num());
    }
    const TMap<FName, FString> Maps = {{TEXT("residence"), ResidencePath},
                                       {TEXT("galaxy"), TEXT("/Game/Maps/Galaxy")},
                                       {TEXT("system"), TEXT("/Game/Maps/System")},
                                       {TEXT("planet"), TEXT("/Game/Maps/Planet")}};
    for (const auto &Entry : Maps)
    {
        if (FPackageName::DoesPackageExist(Entry.Value))
            continue;
        auto World = UEditorLoadingAndSavingUtils::NewBlankMap(false);
        check(World);
        auto Scene = World->SpawnActor<AProceduralScene>();
        Scene->SetActorLabel(Entry.Key.ToString() + TEXT(" scene"));
        Scene->Renderer->Units = Entry.Key == TEXT("planet") ? 100000 : 1000;
        Scene->bStarBackground = Entry.Key == TEXT("galaxy");
        Scene->bCentralStar = Entry.Key == TEXT("system");
        ImportLights(World, false, Scene, nullptr);
        if (!UEditorLoadingAndSavingUtils::SaveMap(World, Entry.Value))
            return 1;
    }
    auto Catalog = Asset<USceneCatalog>(TEXT("/Game/Scenes/Catalog"));
    for (const auto &Entry : Maps)
        if (!Catalog->Levels.Contains(Entry.Key))
            Catalog->Levels.Add(Entry.Key, TSoftObjectPtr<UWorld>(FSoftObjectPath(
                                               Entry.Value + TEXT(".") +
                                               FPackageName::GetLongPackageAssetName(Entry.Value))));
    Save(Catalog);
    UE_LOG(LogTemp, Display, TEXT("Scene asset migration complete. Existing levels preserved."));
    return 0;
}
