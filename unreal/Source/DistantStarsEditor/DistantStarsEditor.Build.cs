using UnrealBuildTool;
public class DistantStarsEditor : ModuleRules
{
    public DistantStarsEditor(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PublicDependencyModuleNames.AddRange(new[] { "Core", "CoreUObject", "Engine", "DistantStars" });
        PrivateDependencyModuleNames.AddRange(new[] { "UnrealEd", "AssetRegistry", "Json", "MeshDescription", "StaticMeshDescription", "RenderCore" });
    }
}
