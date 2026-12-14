namespace SilverPalaceVi.Unreal;

using CUE4Parse.FileProvider;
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

    public void Dispose() => _provider.Dispose();
}
