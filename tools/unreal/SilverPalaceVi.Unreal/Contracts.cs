namespace SilverPalaceVi.Unreal;

public interface IArchiveSession : IDisposable
{
    IReadOnlyList<ArchiveDescriptor> Archives { get; }
    IReadOnlyList<ResourceDescriptor> Resources { get; }
    int RequiredKeyCount { get; }
}

public sealed record ArchiveDescriptor(string Name, bool Mounted, bool Encrypted);

public sealed record ResourceDescriptor(
    string Path,
    string Container,
    long Size,
    bool Encrypted,
    string Compression);

public sealed record InventoryReport
{
    public int SchemaVersion { get; init; } = 1;
    public required string Status { get; init; }
    public string EngineProfile { get; init; } = "GAME_SilverPalace";
    public IReadOnlyList<object> Packages { get; init; } = [];
    public required IReadOnlyList<ArchiveDescriptor> Archives { get; init; }
    public required IReadOnlyList<ResourceDescriptor> Resources { get; init; }
    public required IReadOnlyList<string> Errors { get; init; }
    public IReadOnlyList<string> CoverageLimits { get; init; } = [];
    public IReadOnlyList<object> GameTreeChanges { get; init; } = [];
    public int RequiredKeyCount { get; init; }
}
