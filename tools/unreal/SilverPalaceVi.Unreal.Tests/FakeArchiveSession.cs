namespace SilverPalaceVi.Unreal.Tests;

using SilverPalaceVi.Unreal;

internal sealed class FakeArchiveSession(
    IReadOnlyList<ArchiveDescriptor> archives,
    IReadOnlyList<ResourceDescriptor> resources,
    int requiredKeyCount = 0,
    Func<ResourceDescriptor, IEnumerable<LocresEntry>>? readLocres = null) : IArchiveSession
{
    public IReadOnlyList<ArchiveDescriptor> Archives { get; } = archives;
    public IReadOnlyList<ResourceDescriptor> Resources { get; } = resources;
    public int RequiredKeyCount { get; } = requiredKeyCount;

    public IEnumerable<LocresEntry> ReadLocres(ResourceDescriptor resource) =>
        readLocres?.Invoke(resource) ?? [];

    public void Dispose()
    {
    }
}
