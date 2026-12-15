namespace SilverPalaceVi.Unreal;

public interface IArchiveSession : IDisposable
{
    IReadOnlyList<ArchiveDescriptor> Archives { get; }
    IReadOnlyList<ResourceDescriptor> Resources { get; }
    int RequiredKeyCount { get; }
    IEnumerable<LocresEntry> ReadLocres(ResourceDescriptor resource);
}

public sealed record ArchiveDescriptor(string Name, bool Mounted, bool Encrypted);

public sealed record ResourceDescriptor(
    string Path,
    string Container,
    long Size,
    bool Encrypted,
    string Compression);

public sealed record LocresEntry(string Namespace, string Key, string Text);

public sealed record DecodedLocres
{
    public int SchemaVersion { get; init; } = 1;
    public string Kind { get; init; } = "locres";
    public required string Container { get; init; }
    public required string ResourcePath { get; init; }
    public required string Culture { get; init; }
    public required IReadOnlyList<LocresEntry> Entries { get; init; }
}

public sealed record ExtractionReport
{
    public int SchemaVersion { get; init; } = 1;
    public required string Status { get; init; }
    public string EngineProfile { get; init; } = "GAME_SilverPalace";
    public required IReadOnlyList<ResourceDescriptor> Resources { get; init; }
    public int ParsedResources { get; init; }
    public int EntryCount { get; init; }
    public required IReadOnlyList<string> Errors { get; init; }
    public required IReadOnlyList<string> CoverageLimits { get; init; }
    public IReadOnlyList<object> GameTreeChanges { get; init; } = [];
    public IReadOnlyList<string> SupportedKinds { get; init; } = ["locres"];
}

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
