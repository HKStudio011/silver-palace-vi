namespace SilverPalaceVi.Unreal.Tests;

using SilverPalaceVi.Unreal;

internal sealed class FakeArchiveSession(
    IReadOnlyList<ArchiveDescriptor> archives,
    IReadOnlyList<ResourceDescriptor> resources,
    int requiredKeyCount = 0) : IArchiveSession
{
    public IReadOnlyList<ArchiveDescriptor> Archives { get; } = archives;
    public IReadOnlyList<ResourceDescriptor> Resources { get; } = resources;
    public int RequiredKeyCount { get; } = requiredKeyCount;

    public void Dispose()
    {
    }
}
