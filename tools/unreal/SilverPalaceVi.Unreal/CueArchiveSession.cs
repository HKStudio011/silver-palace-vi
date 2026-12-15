namespace SilverPalaceVi.Unreal;

using CUE4Parse.FileProvider;
using CUE4Parse.UE4.Localization;
using CUE4Parse.UE4.Versions;
using CUE4Parse.UE4.VirtualFileSystem;

public sealed class CueArchiveSession : IArchiveSession
{
    private readonly DefaultFileProvider _provider;

    public CueArchiveSession(string gameRoot)
    {
        _provider = new DefaultFileProvider(
            gameRoot,
            SearchOption.AllDirectories,
            new VersionContainer(EGame.GAME_SilverPalace),
            StringComparer.OrdinalIgnoreCase);
        _provider.Initialize();
        _provider.Mount();
        _provider.LoadVirtualPaths();

        var mounted = _provider.MountedVfs.Select(archive => (Archive: archive, Mounted: true));
        var unloaded = _provider.UnloadedVfs.Select(archive => (Archive: archive, Mounted: false));
        var archives = mounted.Concat(unloaded).ToArray();
        Archives = archives
            .Select(item => new ArchiveDescriptor(item.Archive.Name, item.Mounted, item.Archive.IsEncrypted))
            .ToArray();
        Resources = _provider.MountedVfs
            .SelectMany(archive => archive.Files.Values
                .Where(file => file.Extension.Equals("locres", StringComparison.OrdinalIgnoreCase))
                .Select(file => new ResourceDescriptor(
                    file.Path,
                    archive.Name,
                    file.Size,
                    file.IsEncrypted,
                    file.CompressionMethod.ToString())))
            .ToArray();
        RequiredKeyCount = _provider.RequiredKeys.Count;
    }

    public IReadOnlyList<ArchiveDescriptor> Archives { get; }
    public IReadOnlyList<ResourceDescriptor> Resources { get; }
    public int RequiredKeyCount { get; }

    public IEnumerable<LocresEntry> ReadLocres(ResourceDescriptor resource)
    {
        var archive = _provider.MountedVfs.SingleOrDefault(
            candidate => candidate.Name.Equals(resource.Container, StringComparison.Ordinal));
        if (archive is null)
            throw new FileNotFoundException($"Mounted archive not found: {resource.Container}");
        if (!archive.Files.TryGetValue(resource.Path, out var file))
            throw new FileNotFoundException($"Resource not found in {resource.Container}: {resource.Path}");
        using var reader = file.CreateReader();
        var locres = new FTextLocalizationResource(reader);
        foreach (var namespaceEntries in locres.Entries)
            foreach (var entry in namespaceEntries.Value)
                yield return new LocresEntry(
                    namespaceEntries.Key.Str,
                    entry.Key.Str,
                    entry.Value.LocalizedString);
    }

    public void Dispose() => _provider.Dispose();
}
