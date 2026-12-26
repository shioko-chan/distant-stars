#include "ResidenceTraffic.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "NativeSceneAssets.h"
#include "ResidenceTrafficAsset.h"
namespace
{
constexpr double Radius = 15000, Cap = -3.5, Ground = -240, Margin = 110;
double Wrap(double X, double Period)
{
    return FMath::Fmod(FMath::Fmod(X, Period) + Period, Period);
}
double Smooth(double X)
{
    X = FMath::Clamp(X, 0., 1.);
    return X * X * (3 - 2 * X);
}
double LineLength(const FTrafficLine &Line)
{
    return Line.Ring ? 2 * PI * Radius : 24000 - Margin * 2;
}
FVector2D LinePoint(const FTrafficLine &Line, double Distance)
{
    return Line.Ring ? FVector2D(Wrap(Distance + PI * Radius, 2 * PI * Radius) - PI * Radius, Line.At)
                     : FVector2D(Line.At, Cap + Margin + Distance);
}
FVector2D Train(const FTrafficTrain &Table, double Seconds)
{
    const double T = Wrap(Seconds, Table.Period);
    if (Table.Runs.IsEmpty())
        return FVector2D::ZeroVector;
    const FTrafficRun *Run = &Table.Runs[0];
    for (const auto &R : Table.Runs)
    {
        if (R.Start <= T)
            Run = &R;
        else
            break;
    }
    const double Local = T - Run->Start, From = Run->From, To = Run->To, Duration = Run->Duration;
    double Distance = From, Lateral = Run->After;
    if (Run->Kind == 1)
    {
        const double D = FMath::Abs(To - From), Peak = D >= 42 * 42 / 1.1 ? 42 : FMath::Sqrt(D * 1.1),
                     Ramp = Peak / 1.1;
        const double Covered = Local <= Ramp              ? .55 * Local * Local
                               : Local >= Duration - Ramp ? D - .55 * FMath::Square(Duration - Local)
                                                          : .55 * Ramp * Ramp + Peak * (Local - Ramp);
        Distance += FMath::Sign(To - From) * Covered;
    }
    else if (Run->Kind == 2)
        Lateral = FMath::Lerp(Run->Before, Lateral, Smooth((Local / Duration - .3) / .4));
    return FVector2D(Table.Loop ? Wrap(Distance, Table.Loop) : Distance, Lateral);
}
} // namespace
void FResidenceTraffic::Initialize(const UResidenceTrafficAsset *Asset,
                                   const TArray<FTrafficBinding> &Entries)
{
    Data = Asset;
    Bindings.Empty();
    for (const auto &Entry : Entries)
        Bind(Entry.Group.ToString(), Entry.MotionIndex, Entry.Mesh, Entry.InstanceIndex);
}
void FResidenceTraffic::Bind(const FString &Name, int32 MotionIndex, UInstancedStaticMeshComponent *Mesh,
                             int32 InstanceIndex)
{
    auto &List = Bindings.FindOrAdd(Name);
    if (List.Num() <= MotionIndex)
        List.SetNum(MotionIndex + 1);
    List[MotionIndex] = {Mesh, InstanceIndex};
}
void FResidenceTraffic::Place(const FString &Name, int32 Index, double Arc, double Height, double Axial,
                              const FVector &Size, double Heading)
{
    auto *List = Bindings.Find(Name);
    if (!List || !List->IsValidIndex(Index))
        return;
    const auto &Binding = (*List)[Index];
    auto *Mesh = Binding.Mesh.Get();
    if (!Mesh)
        return;
    const double Angle = Arc / Radius, R = Radius - Height;
    const FVector Position(R * FMath::Sin(Angle), Radius - R * FMath::Cos(Angle), Axial);
    const FQuat Source = FQuat(FVector(0, 0, 1), Angle) * FQuat(FVector(0, 1, 0), Heading),
                Rotation(Source.Z, -Source.X, -Source.Y, Source.W);
    Mesh->UpdateInstanceTransform(
        Binding.Index,
        FTransform(Rotation, DistantStars::ToNative(Position), FVector(Size.Z, Size.X, Size.Y)), false, false,
        true);
}
void FResidenceTraffic::Tick(double Seconds)
{
    if (!Data)
        return;
    int32 TrainIndex = 0;
    for (const auto &T : Data->Trains)
    {
        const auto &Line = T.Line;
        const auto S = Train(T, Seconds + T.Offset);
        const bool Ring = Line.Ring;
        for (int32 C = 0; C < 4; C++)
        {
            auto P = LinePoint(Line, S.X + (C - 1.5) * 23.2);
            if (Ring)
                P.Y += S.Y * 2.7;
            else
                P.X += S.Y * 2.7;
            Place(TEXT("light-rail-cars"), TrainIndex * 4 + C, P.X, Ground + 72 + 2.2, P.Y,
                  FVector(3.1, 3.6, 22), Ring ? PI / 2 : 0);
            Place(TEXT("light-rail-windows"), TrainIndex * 4 + C, P.X, Ground + 72 + 2.6, P.Y,
                  FVector(3.16, .9, 20), Ring ? PI / 2 : 0);
        }
        TrainIndex++;
    }
    const auto Vehicle = [this](int32 I, double Arc, double Height, double Axial, double Heading,
                                double Size) {
        const double X = FMath::Sin(Heading) * 2.7 * Size, Z = FMath::Cos(Heading) * 2.7 * Size;
        Place(TEXT("flying-vehicles"), I, Arc, Height, Axial, FVector(2.2, .8, 5.2) * Size, Heading);
        Place(TEXT("flying-vehicle-lights"), I * 2, Arc - X, Height, Axial - Z, FVector(1.7, .25, .2) * Size,
              Heading);
        Place(TEXT("flying-vehicle-lights"), I * 2 + 1, Arc + X, Height, Axial + Z,
              FVector(1.9, .2, .2) * Size, Heading);
    };
    int32 FlyerIndex = 0;
    for (const auto &F : Data->Flyers)
    {
        const auto &Line = F.Line;
        const bool Ring = Line.Ring;
        const double Length = LineLength(Line), Fraction = Wrap(Seconds * F.Speed / Length + F.Phase, 1);
        const bool Forward = Ring ? F.Direction > 0 : Fraction < .5;
        const double Distance = Ring ? (Forward ? Fraction : 1 - Fraction) * Length
                                     : (Forward ? Fraction * 2 : 2 - Fraction * 2) * Length,
                     Weave = FMath::Sin(Distance / 650 + F.Weave), Lateral = F.Offset + Weave * 5;
        auto P = LinePoint(Line, Distance);
        if (Ring)
            P.Y += Lateral;
        else
            P.X += Lateral;
        Vehicle(FlyerIndex++, P.X, Ground + F.Height + F.Jitter + Weave * 6, P.Y,
                Ring ? (Forward ? PI / 2 : -PI / 2) : (Forward ? 0 : PI), F.Size);
    }
    for (const auto &Route : Data->Routes)
    {
        if (Route.Frames.IsEmpty())
            continue;
        const double T = Wrap(Seconds, Route.Period);
        const auto &Frames = Route.Frames;
        int32 I = 0;
        while (I + 1 < Frames.Num() && Frames[I + 1].Time <= T)
            I++;
        const auto &A = Frames[I];
        const auto &B = Frames[FMath::Min(I + 1, Frames.Num() - 1)];
        const double E = Smooth(B.Time > A.Time ? (T - A.Time) / (B.Time - A.Time) : 0);
        Vehicle(FlyerIndex++, FMath::Lerp(A.Arc, B.Arc, E), FMath::Lerp(A.Height, B.Height, E) + .4,
                FMath::Lerp(A.Axial, B.Axial, E), FMath::Lerp(A.Heading, B.Heading, E), 1.1);
    }
    // UpdateInstanceTransform records deltas in PrimitiveInstanceDataManager (UE 5.8).
    // End-of-frame instance updates upload these without replacing the scene proxy.
}
