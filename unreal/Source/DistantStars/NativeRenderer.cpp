#include "NativeRenderer.h"
#include "Dom/JsonObject.h"
#include "Engine/Texture2D.h"
#include "Engine/StaticMesh.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "GameFramework/Actor.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/Crc.h"
#include "Misc/Paths.h"
#include "NativeSceneAssets.h"
#include "ProceduralMeshComponent.h"
#include "Serialization/JsonSerializer.h"
#include <type_traits>

namespace
{
template <typename T>
bool ReadSpan(const TSharedPtr<FJsonObject> &Data, const TCHAR *Key, TConstArrayView<uint8> Bytes,
              TArray<T> &Out, uint32 &Hash)
{
    if (!Data->HasField(Key))
        return true;
    const TSharedPtr<FJsonObject> *Span = nullptr;
    if (!Data->TryGetObjectField(Key, Span))
        return false;
    double Offset = 0, Count = 0;
    if (!(*Span)->TryGetNumberField(TEXT("offset"), Offset) ||
        !(*Span)->TryGetNumberField(TEXT("count"), Count) || !FMath::IsFinite(Offset) ||
        !FMath::IsFinite(Count) || Offset < 0 || Count < 0 || Offset != FMath::FloorToDouble(Offset) ||
        Count != FMath::FloorToDouble(Count) || Offset > Bytes.Num() ||
        Count > (Bytes.Num() - Offset) / sizeof(T) || Count > 3000000)
        return false;
    Out.SetNumUninitialized(int32(Count));
    if (Count)
    {
        FMemory::Memcpy(Out.GetData(), Bytes.GetData() + int32(Offset), Out.Num() * sizeof(T));
        Hash = FCrc::MemCrc32(Out.GetData(), Out.Num() * sizeof(T), Hash);
    }
    if constexpr (std::is_same_v<T, float>)
        for (float V : Out)
            if (!FMath::IsFinite(V))
                return false;
    return true;
}
FVector V(const TSharedPtr<FJsonValue> &Value)
{
    const auto &A = Value->AsArray();
    return A.Num() == 3 ? FVector(A[0]->AsNumber(), A[1]->AsNumber(), A[2]->AsNumber()) : FVector::ZeroVector;
}
FVector V(const TSharedPtr<FJsonObject> &Data, const TCHAR *Key)
{
    return V(Data->TryGetField(Key));
}
FLinearColor Color(const TSharedPtr<FJsonObject> &Data)
{
    FString S;
    return Data->TryGetStringField(TEXT("color"), S) ? FLinearColor(FColor::FromHex(S)) : FLinearColor::White;
}
} // namespace

UMaterialInstanceDynamic *UNativeRenderer::Material(const TSharedPtr<FJsonObject> &Data)
{
    bool Unlit = false;
    Data->TryGetBoolField(TEXT("unlit"), Unlit);
    double Opacity = 1;
    Data->TryGetNumberField(TEXT("opacity"), Opacity);
    FString Id;
    Data->TryGetStringField(TEXT("id"), Id);
    const bool bSun = Id == TEXT("sun");
    const bool bTerrain = Id.StartsWith(TEXT("tile:"));
    const bool bLine = Data->HasField(TEXT("points"));
    const bool bPlanet = Data->HasField(TEXT("radius")) && !Unlit;
    const TCHAR *Path = bTerrain ? TEXT("/Game/Materials/M_StrategicTerrain")
                        : bLine ? TEXT("/Game/Materials/M_OrbitLine")
                        : bPlanet ? TEXT("/Game/Materials/M_StrategicPlanet")
                        : bSun          ? TEXT("/Game/Materials/M_Sun")
                        : Opacity < 1 ? TEXT("/Game/Materials/M_SceneGlass")
                        : Unlit       ? TEXT("/Game/Materials/M_SceneUnlit")
                                      : TEXT("/Game/Materials/M_SceneLit");
    auto Result = UMaterialInstanceDynamic::Create(LoadObject<UMaterialInterface>(nullptr, Path), GetOwner());
    Result->SetVectorParameterValue(TEXT("Color"), Color(Data));
    Result->SetScalarParameterValue(TEXT("Opacity"), Opacity);
    Result->SetScalarParameterValue(TEXT("FlipY"), 0);
    Result->SetVectorParameterValue(TEXT("SunDirection"), FLinearColor(LightDirection));
    if (bTerrain)
    {
        FString TexturePath;
        Data->TryGetStringField(TEXT("texture"), TexturePath);
        Result->SetScalarParameterValue(TEXT("AtmosphereStrength"), TexturePath.Contains(TEXT("earth_daymap")) ? .35f : 0.f);
    }
    if (bSun) Result->SetScalarParameterValue(TEXT("EmissiveNits"), 800.f);
    if (bPlanet)
    {
        FString TexturePath;
        Data->TryGetStringField(TEXT("texture"), TexturePath);
        // Atmosphere on gaseous/terrestrial worlds, none on airless rocks.
        const bool bAirless = TexturePath.Contains(TEXT("moon")) || TexturePath.Contains(TEXT("mercury"));
        Result->SetScalarParameterValue(TEXT("AtmosphereStrength"), bAirless ? 0.f : .7f);
    }
    LineMaterials.Remove(Id);
    if (bLine)
    {
        LineMaterials.Add(Id, Result);
        double Width = .008;
        Data->TryGetNumberField(TEXT("width"), Width);
        Result->SetScalarParameterValue(TEXT("WidthPixels"), FMath::Clamp(Width / .008 * 1.5, .8, 4.));
        Result->SetScalarParameterValue(TEXT("PixelScale"), PixelScale);
        Result->SetVectorParameterValue(TEXT("ViewPosition"), FLinearColor(ViewPosition));
        Result->SetVectorParameterValue(TEXT("ViewForward"), FLinearColor(ViewForward));
    }
    FString Texture;
    if (Data->TryGetStringField(TEXT("texture"), Texture) &&
        (Texture.StartsWith(TEXT("/textures/")) || Texture.StartsWith(TEXT("/native/"))) &&
        !Texture.Contains(TEXT("..")))
    {
        auto *Found = Textures.Find(Texture);
        UTexture2D *Image = Found ? Found->Get() : nullptr;
        if (!Image)
        {
            const FString Asset = TEXT("/Game/Textures/Solar/T_") + FPaths::GetBaseFilename(Texture);
            Image = LoadObject<UTexture2D>(nullptr, *Asset);
            if (Image)
                Textures.Add(Texture, Image);
            else
                UE_LOG(LogTemp, Error, TEXT("Missing cooked texture %s. Run unreal:prepare."), *Asset);
        }
        if (Image)
            Result->SetTextureParameterValue(TEXT("BaseTexture"), Image);
    }
    return Result;
}
bool UNativeRenderer::UpdateObjects(const TSharedPtr<FJsonObject> &Data, TConstArrayView<uint8> Bytes,
                                    bool Replace, FString &Error)
{
    const TArray<TSharedPtr<FJsonValue>> *Values = nullptr;
    TSet<FString> IDs;
    if (Data->TryGetArrayField(TEXT("objects"), Values))
        for (const auto &Value : *Values)
        {
            auto Object = Value->AsObject();
            if (!Object)
                continue;
            FString Id;
            if (!Object->TryGetStringField(TEXT("id"), Id))
                continue;
            IDs.Add(Id);
            if (!PutObject(Object, Bytes, Error))
                return false;
        }
    if (Replace)
    {
        TArray<FString> Remove;
        for (const auto &Pair : Objects)
            if (!IDs.Contains(Pair.Key) && !Pair.Key.StartsWith(TEXT("tile:")))
                Remove.Add(Pair.Key);
        for (const auto &Id : Remove)
        {
            Objects[Id]->DestroyComponent();
            Objects.Remove(Id);
            LineMaterials.Remove(Id);
            ObjectSignatures.Remove(Id);
        }
    }
    if (Replace)
    {
        TArray<FString> RemovedStars;
        for (const auto &Entry : StarData)
            if (!IDs.Contains(Entry.Key)) RemovedStars.Add(Entry.Key);
        for (const auto &Id : RemovedStars)
        {
            StarData.Remove(Id); ObjectSignatures.Remove(Id); bStarsDirty = true;
        }
    }
    if (Data->TryGetArrayField(TEXT("remove"), Values))
        for (const auto &Value : *Values)
        {
            if (StarData.Remove(Value->AsString()))
            {
                ObjectSignatures.Remove(Value->AsString()); bStarsDirty = true;
            }
            if (auto *Object = Objects.Find(Value->AsString()))
            {
                (*Object)->DestroyComponent();
                Objects.Remove(Value->AsString());
                LineMaterials.Remove(Value->AsString());
                ObjectSignatures.Remove(Value->AsString());
            }
        }
    if (bStarsDirty) RefreshStars();
    return true;
}

bool UNativeRenderer::PutObject(const TSharedPtr<FJsonObject> &Data, TConstArrayView<uint8> Bytes,
                                FString &Error)
{
    const FString Id = Data->GetStringField(TEXT("id"));
    FString Serialized;
    FJsonSerializer::Serialize(Data.ToSharedRef(), TJsonWriterFactory<>::Create(&Serialized));
    uint32 Signature = FCrc::StrCrc32(*Serialized);
    TArray<float> VertexData, NormalData, UVData, PointData;
    TArray<uint32> IndexData;
    if (!ReadSpan(Data, TEXT("positions"), Bytes, VertexData, Signature) ||
        !ReadSpan(Data, TEXT("normals"), Bytes, NormalData, Signature) ||
        !ReadSpan(Data, TEXT("uv"), Bytes, UVData, Signature) ||
        !ReadSpan(Data, TEXT("points"), Bytes, PointData, Signature) ||
        !ReadSpan(Data, TEXT("indices"), Bytes, IndexData, Signature))
    {
        Error = TEXT("Invalid geometry buffer range: ") + Id;
        return false;
    }
    if (const auto *Previous = ObjectSignatures.Find(Id); Previous && *Previous == Signature)
        return true;
    bool bUnlit = false;
    Data->TryGetBoolField(TEXT("unlit"), bUnlit);
    if (Data->HasField(TEXT("radius")) && ((bStarfield && bUnlit && !Id.StartsWith(TEXT("ship:"))) || Id == TEXT("sun")))
    {
        FNativeStar Star;
        Star.Position = DistantStars::ToNative(V(Data, TEXT("position")), Units);
        Star.Radius = Data->GetNumberField(TEXT("radius")) * Units * (Id == TEXT("sun") ? 3.5 : 2.5);
        Star.Colour = Color(Data);
        Star.Nits = Id == TEXT("sun") ? 25 : 16;
        StarData.Add(Id, Star); bStarsDirty = true;
        if (Id != TEXT("sun"))
        {
            ObjectSignatures.Add(Id, Signature);
            return true;
        }
    }
    TArray<FVector> Positions, Normals;
    TArray<int32> Indices;
    TArray<FVector2D> UV;
    double Radius = 0;
    FVector MeshOrigin = FVector::ZeroVector;
    if (PointData.Num() % 3)
    {
        Error = TEXT("Invalid line vertex count");
        return false;
    }
    if (Data->TryGetNumberField(TEXT("radius"), Radius))
    {
        const FVector Center = V(Data, TEXT("position"));
        MeshOrigin = DistantStars::ToNative(Center, Units);
        constexpr int32 W = 48, H = 24;
        for (int32 Y = 0; Y <= H; ++Y)
            for (int32 X = 0; X <= W; ++X)
            {
                const double Latitude = (.5 - double(Y) / H) * PI, Longitude = (double(X) / W - .5) * 2 * PI;
                const FVector N(FMath::Cos(Latitude) * FMath::Cos(Longitude), FMath::Sin(Latitude),
                                -FMath::Cos(Latitude) * FMath::Sin(Longitude));
                Positions.Add(DistantStars::ToNative(N * Radius, Units));
                Normals.Add(DistantStars::ToNative(N, 1));
                UV.Add(FVector2D(double(X) / W, double(Y) / H));
            }
        for (int32 Y = 0; Y < H; ++Y)
            for (int32 X = 0; X < W; ++X)
            {
                const int32 A = Y * (W + 1) + X, B = A + 1, C = A + W + 1, D = C + 1;
                Indices.Append({A, C, B, B, C, D});
            }
    }
    else if (!PointData.IsEmpty())
    {
        for (int32 I = 1; I < PointData.Num() / 3; ++I)
        {
            const FVector A = DistantStars::ToNative(FVector(PointData[(I - 1) * 3],
                                                             PointData[(I - 1) * 3 + 1],
                                                             PointData[(I - 1) * 3 + 2]),
                                                     Units),
                          B = DistantStars::ToNative(
                              FVector(PointData[I * 3], PointData[I * 3 + 1], PointData[I * 3 + 2]), Units),
                          Axis = (B - A).GetSafeNormal();
            if (Axis.IsNearlyZero())
                continue;
            const int32 Base = Positions.Num();
            // Camera-facing ribbon expansion happens in the material, keeping pixel
            // width stable while zooming without rebuilding the geometry.
            Positions.Append({A, A, B, B});
            Normals.Append({Axis, Axis, Axis, Axis});
            UV.Append({FVector2D(0, 0), FVector2D(0, 1), FVector2D(1, 0), FVector2D(1, 1)});
            Indices.Append({Base, Base + 1, Base + 2, Base + 1, Base + 3, Base + 2});
        }
    }
    else if (!VertexData.IsEmpty())
    {
        if (VertexData.Num() % 3 || IndexData.Num() % 3 ||
            (NormalData.Num() && NormalData.Num() != VertexData.Num()) ||
            (UVData.Num() && UVData.Num() != VertexData.Num() / 3 * 2))
        {
            Error = TEXT("Invalid geometry attribute lengths: ") + Id;
            return false;
        }
        for (int32 I = 0; I < VertexData.Num(); I += 3)
            Positions.Add(
                DistantStars::ToNative(FVector(VertexData[I], VertexData[I + 1], VertexData[I + 2]), Units));
        for (uint32 Index : IndexData)
        {
            if (Index >= uint32(Positions.Num()))
            {
                Error = TEXT("Geometry index out of bounds: ") + Id;
                return false;
            }
            Indices.Add(Index);
        }
        for (int32 I = 0; I < NormalData.Num(); I += 3)
            Normals.Add(
                DistantStars::ToNative(FVector(NormalData[I], NormalData[I + 1], NormalData[I + 2]), 1));
        for (int32 I = 0; I < UVData.Num(); I += 2)
            UV.Add(FVector2D(UVData[I], UVData[I + 1]));
    }
    if (Positions.IsEmpty())
        return true;
    auto *Found = Objects.Find(Id);
    auto *Mesh = Found ? Found->Get() : nullptr;
    if (!Mesh)
    {
        Mesh = NewObject<UProceduralMeshComponent>(GetOwner());
        GetOwner()->AddInstanceComponent(Mesh);
        Mesh->SetupAttachment(this);
        Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Mesh->SetCastShadow(false);
        Mesh->SetBoundsScale(1.1f);
        Mesh->RegisterComponent();
        Objects.Add(Id, Mesh);
    }
    Mesh->SetRelativeLocation(MeshOrigin);
    Mesh->CreateMeshSection_LinearColor(0, Positions, Indices, Normals, UV, TArray<FLinearColor>(),
                                        TArray<FProcMeshTangent>(), false);
    Mesh->SetMaterial(0, Material(Data));
    ObjectSignatures.Add(Id, Signature);
    return true;
}

UInstancedStaticMeshComponent *UNativeRenderer::SpriteBatch(const TCHAR *MaterialPath)
{
    auto Batch = NewObject<UInstancedStaticMeshComponent>(GetOwner());
    GetOwner()->AddInstanceComponent(Batch);
    Batch->SetupAttachment(this);
    Batch->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Geometry/SM_StarQuad")));
    Batch->SetMaterial(0, LoadObject<UMaterialInterface>(nullptr, MaterialPath));
    Batch->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    Batch->SetCastShadow(false);
    Batch->SetBoundsScale(2.f);
    Batch->NumCustomDataFloats = 8;
    Batch->RegisterComponent();
    return Batch;
}
void UNativeRenderer::AddSprite(UInstancedStaticMeshComponent *Batch, const FNativeStar &Star)
{
    const int32 Index = Batch->AddInstance(FTransform(FQuat::Identity, Star.Position, FVector(Star.Radius / 50.)));
    const float Values[] = {float(Star.Position.X), float(Star.Position.Y), float(Star.Position.Z),
                             float(Star.Radius), Star.Colour.R, Star.Colour.G, Star.Colour.B, Star.Nits};
    for (int32 I = 0; I < 8; ++I) Batch->SetCustomDataValue(Index, I, Values[I], false);
}
void UNativeRenderer::RefreshStars()
{
    if (!Stars) Stars = SpriteBatch(TEXT("/Game/Materials/M_StarSprite"));
    Stars->ClearInstances();
    for (const auto &Entry : StarData) AddSprite(Stars, Entry.Value);
    Stars->MarkRenderStateDirty();
    bStarsDirty = false;
}
void UNativeRenderer::UpdateView(const FVector &Position, const FVector &Forward, double VerticalFOV, double Height)
{
    ViewPosition = Position; ViewForward = Forward;
    PixelScale = 2 * FMath::Tan(FMath::DegreesToRadians(VerticalFOV * .5)) / FMath::Max(1., Height);
    for (const auto &Entry : LineMaterials)
        {
            auto M = Entry.Value;
            M->SetVectorParameterValue(TEXT("ViewPosition"), FLinearColor(Position));
            M->SetVectorParameterValue(TEXT("ViewForward"), FLinearColor(Forward));
            M->SetScalarParameterValue(TEXT("PixelScale"), PixelScale);
        }
}
void UNativeRenderer::BuildBackground()
{
    if (Background) return;
    Background = SpriteBatch(TEXT("/Game/Materials/M_StarSprite"));
    FRandomStream Random(71039);
    const FLinearColor Colours[] = {FLinearColor(.65,.78,1), FLinearColor(1,.92,.75), FLinearColor(1,.58,.32)};
    for (int32 I = 0; I < 4200; ++I)
    {
        const double Distance = 65 + Random.FRand() * 40, Angle = Random.FRand() * 2 * PI;
        FNativeStar Star;
        Star.Position = DistantStars::ToNative(FVector(FMath::Cos(Angle)*Distance, (Random.FRand()-.5)*95, FMath::Sin(Angle)*Distance),1000);
        Star.Radius = 80 + Random.FRand()*100;
        Star.Colour = Colours[Random.RandRange(0,2)];
        Star.Nits = 2 + 8 * FMath::Pow(Random.FRand(),3);
        AddSprite(Background,Star);
    }
    Background->MarkRenderStateDirty();
    Nebula = SpriteBatch(TEXT("/Game/Materials/M_Nebula"));
    for (int32 I = 0; I < 18; ++I)
    {
        const double Angle = I * 2 * PI / 18;
        FNativeStar Patch;
        Patch.Position = DistantStars::ToNative(FVector(FMath::Cos(Angle)*85, FMath::Sin(Angle*2)*8-15, FMath::Sin(Angle)*85),1000);
        Patch.Radius = 24000;
        Patch.Colour = I % 3 ? FLinearColor(.1,.24,.45) : FLinearColor(.35,.12,.2);
        Patch.Nits = .18;
        AddSprite(Nebula,Patch);
    }
    Nebula->MarkRenderStateDirty();
}
