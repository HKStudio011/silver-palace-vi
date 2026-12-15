namespace SilverPalaceVi.Unreal.Tests;

using System.Text.Json;
using SilverPalaceVi.Unreal;
using Xunit;

public sealed class ExtractionTests
{
    private const string ResourcePath = "SilverPalace/Content/Localization/Game/en/Game.locres";

    private static ResourceDescriptor Resource(string container, string path = ResourcePath) =>
        new(path, container, 42, false, "None");

    private static string TestDirectory() => Path.Combine(
        AppContext.BaseDirectory, "extraction-test", Guid.NewGuid().ToString("N"));

    private static JsonElement ReadJson(string path) =>
        JsonDocument.Parse(File.ReadAllText(path)).RootElement.Clone();

    [Fact]
    public void Extract_PreservesSamePathFromDifferentContainers()
    {
        var first = Resource("first.pak");
        var second = Resource("second.pak");
        using var session = new FakeArchiveSession(
            [new ArchiveDescriptor("first.pak", true, false), new ArchiveDescriptor("second.pak", true, false)],
            [second, first],
            readLocres: resource => [new LocresEntry("ui", "start", resource.Container)]);
        var output = TestDirectory();
        var repeat = TestDirectory();

        try
        {
            var report = CommandHandlers.ExtractLocres(session, output);
            var repeatedReport = CommandHandlers.ExtractLocres(session, repeat);

            Assert.Equal("PASS", report.Status);
            Assert.Equal(2, report.ParsedResources);
            Assert.Equal(2, report.EntryCount);
            Assert.Equal(["first.pak", "second.pak"], report.Resources.Select(resource => resource.Container));
            foreach (var container in new[] { "first.pak", "second.pak" })
            {
                var relative = Path.Combine(container, ResourcePath + ".json");
                var document = ReadJson(Path.Combine(output, relative));
                Assert.Equal(1, document.GetProperty("schema_version").GetInt32());
                Assert.Equal("locres", document.GetProperty("kind").GetString());
                Assert.Equal(container, document.GetProperty("container").GetString());
                Assert.Equal(ResourcePath, document.GetProperty("resource_path").GetString());
                Assert.Equal("en", document.GetProperty("culture").GetString());
                Assert.Equal(container, document.GetProperty("entries")[0].GetProperty("text").GetString());
                Assert.Equal(
                    File.ReadAllBytes(Path.Combine(output, relative)),
                    File.ReadAllBytes(Path.Combine(repeat, relative)));
            }
            Assert.Equal(report.Status, repeatedReport.Status);
        }
        finally
        {
            if (Directory.Exists(output)) Directory.Delete(output, recursive: true);
            if (Directory.Exists(repeat)) Directory.Delete(repeat, recursive: true);
        }
    }

    [Fact]
    public void Extract_RoundTripsUnicodeQuotesCrLfAndTokensAsJson()
    {
        const string text = "Xin chào \"{Player}\"\r\nDòng 2 <b>%s</b> [0]";
        var resource = Resource("unicode.pak");
        using var session = new FakeArchiveSession(
            [new ArchiveDescriptor("unicode.pak", true, false)],
            [resource],
            readLocres: _ =>
            [
                new LocresEntry("z-namespace", "z-key", "sau"),
                new LocresEntry("ui/\"~", "key/\"~", text),
            ]);
        var output = TestDirectory();

        try
        {
            var report = CommandHandlers.ExtractLocres(session, output);
            var path = Path.Combine(output, "unicode.pak", ResourcePath + ".json");
            var document = ReadJson(path);

            Assert.Equal("PASS", report.Status);
            Assert.Equal(2, report.EntryCount);
            Assert.Equal("ui/\"~", document.GetProperty("entries")[0].GetProperty("namespace").GetString());
            Assert.Equal("key/\"~", document.GetProperty("entries")[0].GetProperty("key").GetString());
            Assert.Equal(text, document.GetProperty("entries")[0].GetProperty("text").GetString());
            Assert.Equal("z-key", document.GetProperty("entries")[1].GetProperty("key").GetString());
            Assert.False(File.Exists(Path.ChangeExtension(path, ".csv")));
        }
        finally
        {
            if (Directory.Exists(output)) Directory.Delete(output, recursive: true);
        }
    }

    [Fact]
    public void Extract_ReportsResourceError()
    {
        var good = Resource("good.pak");
        var bad = Resource("bad.pak");
        var archives = new[]
        {
            new ArchiveDescriptor("good.pak", true, false),
            new ArchiveDescriptor("bad.pak", true, false),
        };
        IEnumerable<LocresEntry> Read(ResourceDescriptor resource) => resource.Container == "bad.pak"
            ? throw new InvalidDataException("synthetic malformed codec")
            : [new LocresEntry("ui", "ok", "Synthetic text")];
        var partialOutput = TestDirectory();
        var blockedOutput = TestDirectory();

        try
        {
            using (var session = new FakeArchiveSession(archives, [good, bad], readLocres: Read))
            {
                var report = CommandHandlers.ExtractLocres(session, partialOutput);

                Assert.Equal("PARTIAL", report.Status);
                Assert.Equal(1, report.ParsedResources);
                Assert.Contains(report.Errors, error => error.Contains("bad.pak", StringComparison.Ordinal));
                Assert.True(File.Exists(Path.Combine(partialOutput, "good.pak", ResourcePath + ".json")));
                Assert.False(File.Exists(Path.Combine(partialOutput, "bad.pak", ResourcePath + ".json")));
            }

            using (var session = new FakeArchiveSession(archives, [bad], readLocres: Read))
            {
                var report = CommandHandlers.ExtractLocres(session, blockedOutput);

                Assert.Equal("BLOCKED", report.Status);
                Assert.Equal(0, report.ParsedResources);
                Assert.False(File.Exists(Path.Combine(blockedOutput, "bad.pak", ResourcePath + ".json")));
            }
        }
        finally
        {
            if (Directory.Exists(partialOutput)) Directory.Delete(partialOutput, recursive: true);
            if (Directory.Exists(blockedOutput)) Directory.Delete(blockedOutput, recursive: true);
        }
    }

    [Theory]
    [InlineData("/absolute/Game.locres")]
    [InlineData("../escape.locres")]
    [InlineData("SilverPalace/../escape.locres")]
    [InlineData("C:/absolute/Game.locres")]
    public void Extract_RejectsUnsafeResourcePaths(string path)
    {
        var resource = Resource("unsafe.pak", path);
        using var session = new FakeArchiveSession(
            [new ArchiveDescriptor("unsafe.pak", true, false)],
            [resource],
            readLocres: _ => throw new InvalidDataException("unsafe resource must not be read"));
        var output = TestDirectory();

        try
        {
            var report = CommandHandlers.ExtractLocres(session, output);

            Assert.Equal("BLOCKED", report.Status);
            Assert.Equal(0, report.ParsedResources);
            Assert.Contains(report.Errors, error => error.Contains("unsafe", StringComparison.OrdinalIgnoreCase));
            Assert.False(Directory.Exists(output) && Directory.EnumerateFiles(output, "*", SearchOption.AllDirectories).Any());
        }
        finally
        {
            if (Directory.Exists(output)) Directory.Delete(output, recursive: true);
        }
    }

    [Fact]
    public void Extract_RejectsDuplicateOutputCollisions()
    {
        var resource = Resource("duplicate.pak");
        using var session = new FakeArchiveSession(
            [new ArchiveDescriptor("duplicate.pak", true, false)],
            [resource, resource],
            readLocres: _ => [new LocresEntry("ui", "key", "Synthetic text")]);
        var output = TestDirectory();

        try
        {
            var report = CommandHandlers.ExtractLocres(session, output);

            Assert.Equal("PARTIAL", report.Status);
            Assert.Equal(1, report.ParsedResources);
            Assert.Contains(report.Errors, error => error.Contains("collision", StringComparison.OrdinalIgnoreCase));
            Assert.True(File.Exists(Path.Combine(output, "duplicate.pak", ResourcePath + ".json")));
        }
        finally
        {
            if (Directory.Exists(output)) Directory.Delete(output, recursive: true);
        }
    }

    [Fact]
    public void Extract_ReportsNoLocresEmptyAndUnsupportedCoverage()
    {
        var empty = Resource("empty.pak");
        var unsupported = Resource("strings.uasset", "SilverPalace/Content/Strings.uasset");
        var output = TestDirectory();
        var noLocresOutput = TestDirectory();
        var unsupportedOutput = TestDirectory();

        try
        {
            using (var session = new FakeArchiveSession(
                       [new ArchiveDescriptor("empty.pak", true, false)],
                       [empty, unsupported],
                       readLocres: _ => []))
            {
                var report = CommandHandlers.ExtractLocres(session, output);

                Assert.Equal("PARTIAL", report.Status);
                Assert.Equal(1, report.ParsedResources);
                Assert.Equal(0, report.EntryCount);
                Assert.Equal(["locres"], report.SupportedKinds);
                Assert.Contains(report.CoverageLimits, limit => limit.Contains("no text", StringComparison.OrdinalIgnoreCase));
                Assert.Contains(report.CoverageLimits, limit => limit.Contains("StringTable/DataTable", StringComparison.Ordinal));
                Assert.Single(report.Resources);
            }

            using (var session = new FakeArchiveSession([new ArchiveDescriptor("none.pak", true, false)], []))
            {
                var report = CommandHandlers.ExtractLocres(session, noLocresOutput);
                Assert.Equal("BLOCKED", report.Status);
                Assert.Contains(report.CoverageLimits, limit => limit.Contains("No .locres", StringComparison.Ordinal));
            }

            using (var session = new FakeArchiveSession(
                       [new ArchiveDescriptor("strings.uasset", true, false)], [unsupported]))
            {
                var report = CommandHandlers.ExtractLocres(session, unsupportedOutput);
                Assert.Equal("BLOCKED", report.Status);
                Assert.Empty(report.Resources);
                Assert.Contains(report.CoverageLimits, limit => limit.Contains("StringTable/DataTable", StringComparison.Ordinal));
            }
        }
        finally
        {
            foreach (var directory in new[] { output, noLocresOutput, unsupportedOutput })
                if (Directory.Exists(directory)) Directory.Delete(directory, recursive: true);
        }
    }

    [Fact]
    public void Program_RejectsMalformedExtractionInventoryWithoutThrowing()
    {
        var root = TestDirectory();
        var game = Path.Combine(root, "game");
        var inventory = Path.Combine(root, "inventory.json");
        Directory.CreateDirectory(game);
        File.WriteAllText(inventory, "{\"schema_version\":\"wrong\",\"engine_profile\":\"GAME_SilverPalace\",\"packages\":[],\"resources\":[]}");

        try
        {
            var exit = Program.Main([
                "extract-locres", "--game-root", game, "--inventory", inventory,
                "--output", Path.Combine(root, "decoded"), "--report", Path.Combine(root, "report.json"),
            ]);

            Assert.Equal(2, exit);
            Assert.False(File.Exists(Path.Combine(root, "report.json")));
        }
        finally
        {
            if (Directory.Exists(root)) Directory.Delete(root, recursive: true);
        }
    }

    [Fact]
    public void Program_RejectsExtractionOutputParentLinkIntoGame()
    {
        var root = TestDirectory();
        var game = Path.Combine(root, "game");
        var alias = Path.Combine(root, "alias");
        var inventory = Path.Combine(root, "inventory.json");
        Directory.CreateDirectory(game);
        File.WriteAllText(inventory, "{\"schema_version\":1,\"engine_profile\":\"GAME_SilverPalace\",\"packages\":[],\"resources\":[]}");

        try
        {
            Directory.CreateSymbolicLink(alias, game);

            var exit = Program.Main([
                "extract-locres", "--game-root", game, "--inventory", inventory,
                "--output", Path.Combine(alias, "decoded"), "--report", Path.Combine(root, "report.json"),
            ]);

            Assert.Equal(2, exit);
            Assert.False(File.Exists(Path.Combine(game, "decoded", "report.json")));
        }
        finally
        {
            if (Directory.Exists(alias)) Directory.Delete(alias);
            if (Directory.Exists(root)) Directory.Delete(root, recursive: true);
        }
    }

    [Fact]
    public void Program_RejectsExtractionReportLinkIntoGame()
    {
        var root = TestDirectory();
        var game = Path.Combine(root, "game");
        var inventory = Path.Combine(root, "inventory.json");
        var report = Path.Combine(root, "report.json");
        var target = Path.Combine(game, "target.json");
        Directory.CreateDirectory(game);
        File.WriteAllText(inventory, "{\"schema_version\":1,\"engine_profile\":\"GAME_SilverPalace\",\"packages\":[],\"resources\":[]}");
        File.WriteAllText(target, "synthetic sentinel");

        try
        {
            File.CreateSymbolicLink(report, target);

            var exit = Program.Main([
                "extract-locres", "--game-root", game, "--inventory", inventory,
                "--output", Path.Combine(root, "decoded"), "--report", report,
            ]);

            Assert.Equal(2, exit);
            Assert.Equal("synthetic sentinel", File.ReadAllText(target));
        }
        finally
        {
            if (File.Exists(report)) File.Delete(report);
            if (Directory.Exists(root)) Directory.Delete(root, recursive: true);
        }
    }
}
