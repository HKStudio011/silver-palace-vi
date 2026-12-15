namespace SilverPalaceVi.Unreal.Tests;

using System.Text.Json;
using SilverPalaceVi.Unreal;
using Xunit;

public sealed class InventoryTests
{
    [Fact]
    public void Inventory_ReportsBlockedWithoutKeySubmission()
    {
        using var session = new FakeArchiveSession(
            [new ArchiveDescriptor("encrypted.pak", Mounted: false, Encrypted: true)],
            [],
            requiredKeyCount: 1);

        var report = CommandHandlers.BuildInventory(session);

        Assert.Equal("BLOCKED", report.Status);
        Assert.Equal(1, report.RequiredKeyCount);
        Assert.Empty(report.Resources);
        Assert.Contains(report.Errors, error => error.Contains("encrypted.pak", StringComparison.Ordinal));
        Assert.Contains(report.Errors, error => error.Contains("1", StringComparison.Ordinal));
    }

    [Fact]
    public void Inventory_ReportsPartialForMixedMountedAndUnloadedArchives()
    {
        using var session = new FakeArchiveSession(
            [
                new ArchiveDescriptor("readable.pak", Mounted: true, Encrypted: false),
                new ArchiveDescriptor("locked.utoc", Mounted: false, Encrypted: true),
            ],
            [new ResourceDescriptor("Game/Localization/en/Game.locres", "readable.pak", 42, false, "None")],
            requiredKeyCount: 1);

        var report = CommandHandlers.BuildInventory(session);

        Assert.Equal("PARTIAL", report.Status);
        Assert.Single(report.Resources);
    }

    [Fact]
    public void Inventory_DoesNotPassForMountedEncryptedArchive()
    {
        using var session = new FakeArchiveSession(
            [new ArchiveDescriptor("mounted-encrypted.pak", Mounted: true, Encrypted: true)],
            []);

        var report = CommandHandlers.BuildInventory(session);

        Assert.Equal("PARTIAL", report.Status);
        Assert.Contains(report.Errors, error => error.Contains("mounted-encrypted.pak", StringComparison.Ordinal));
    }

    [Fact]
    public void Inventory_ReportsPassWhenEveryArchiveIsReadable()
    {
        using var session = new FakeArchiveSession(
            [new ArchiveDescriptor("readable.pak", Mounted: true, Encrypted: false)],
            [new ResourceDescriptor("Game/Localization/en/Game.locres", "readable.pak", 42, false, "None")]);

        var report = CommandHandlers.BuildInventory(session);

        Assert.Equal("PASS", report.Status);
        Assert.Empty(report.Errors);
        Assert.Equal("GAME_SilverPalace", report.EngineProfile);
    }

    [Fact]
    public void Inventory_PreservesDuplicatePathsAndResourceMetadata()
    {
        const string path = "SilverPalace/Content/Localization/Game/en/Game.locres";
        using var session = new FakeArchiveSession(
            [
                new ArchiveDescriptor("first.pak", Mounted: true, Encrypted: false),
                new ArchiveDescriptor("second.pak", Mounted: true, Encrypted: false),
            ],
            [
                new ResourceDescriptor(path, "second.pak", 256, true, "Oodle"),
                new ResourceDescriptor(path, "first.pak", 128, false, "None"),
            ]);

        var report = CommandHandlers.BuildInventory(session);

        Assert.Equal(2, report.Resources.Count);
        Assert.Equal(["first.pak", "second.pak"], report.Resources.Select(resource => resource.Container));
        Assert.All(report.Resources, resource => Assert.Equal(path, resource.Path));
        Assert.Equal(128, report.Resources[0].Size);
        Assert.False(report.Resources[0].Encrypted);
        Assert.Equal("None", report.Resources[0].Compression);
        Assert.Equal(256, report.Resources[1].Size);
        Assert.True(report.Resources[1].Encrypted);
        Assert.Equal("Oodle", report.Resources[1].Compression);
    }

    [Fact]
    public void Program_RejectsOutputParentLinkIntoGame()
    {
        var root = Path.Combine(AppContext.BaseDirectory, "inventory-test", Guid.NewGuid().ToString("N"));
        var game = Path.Combine(root, "game");
        var alias = Path.Combine(root, "alias");
        var target = Path.Combine(game, "report.json");
        Directory.CreateDirectory(game);
        File.WriteAllText(target, "synthetic sentinel");

        try
        {
            Directory.CreateSymbolicLink(alias, game);

            var exit = Program.Main(["inventory", "--game-root", game, "--output", Path.Combine(alias, "report.json")]);

            Assert.Equal(2, exit);
            Assert.Equal("synthetic sentinel", File.ReadAllText(target));
        }
        finally
        {
            if (Directory.Exists(alias)) Directory.Delete(alias);
            if (Directory.Exists(root)) Directory.Delete(root, recursive: true);
        }
    }

    [Fact]
    public void Program_RejectsExistingOutputFileLinkIntoGame()
    {
        var root = Path.Combine(AppContext.BaseDirectory, "inventory-test", Guid.NewGuid().ToString("N"));
        var game = Path.Combine(root, "game");
        var output = Path.Combine(root, "report.json");
        var target = Path.Combine(game, "target.json");
        Directory.CreateDirectory(game);
        File.WriteAllText(target, "synthetic sentinel");

        try
        {
            File.CreateSymbolicLink(output, target);

            var exit = Program.Main(["inventory", "--game-root", game, "--output", output]);

            Assert.Equal(2, exit);
            Assert.Equal("synthetic sentinel", File.ReadAllText(target));
        }
        finally
        {
            if (File.Exists(output)) File.Delete(output);
            if (Directory.Exists(root)) Directory.Delete(root, recursive: true);
        }
    }

    [Fact]
    public void Inventory_WritesDeterministicUtf8ReportWithRequiredFields()
    {
        using var session = new FakeArchiveSession(
            [new ArchiveDescriptor("readable.pak", Mounted: true, Encrypted: false)],
            [new ResourceDescriptor("Game/Localization/en/Game.locres", "readable.pak", 42, false, "None")]);
        var report = CommandHandlers.BuildInventory(session);
        var directory = Path.Combine(AppContext.BaseDirectory, "inventory-test", Guid.NewGuid().ToString("N"));
        var first = Path.Combine(directory, "first.json");
        var second = Path.Combine(directory, "second.json");

        try
        {
            CommandHandlers.WriteInventory(report, first);
            CommandHandlers.WriteInventory(report, second);

            Assert.Equal(File.ReadAllBytes(first), File.ReadAllBytes(second));
            using var document = JsonDocument.Parse(File.ReadAllText(first));
            var root = document.RootElement;
            foreach (var field in new[]
                     {
                         "schema_version", "status", "engine_profile", "packages", "archives",
                         "resources", "errors", "coverage_limits", "game_tree_changes",
                     })
            {
                Assert.True(root.TryGetProperty(field, out _), $"Missing report field {field}");
            }
            Assert.Equal("Game/Localization/en/Game.locres", root.GetProperty("resources")[0].GetProperty("path").GetString());
            Assert.Equal("readable.pak", root.GetProperty("resources")[0].GetProperty("container").GetString());
            Assert.Equal(42, root.GetProperty("resources")[0].GetProperty("size").GetInt64());
            Assert.False(root.GetProperty("resources")[0].GetProperty("encrypted").GetBoolean());
            Assert.Equal("None", root.GetProperty("resources")[0].GetProperty("compression").GetString());
        }
        finally
        {
            if (Directory.Exists(directory)) Directory.Delete(directory, recursive: true);
        }
    }
}
