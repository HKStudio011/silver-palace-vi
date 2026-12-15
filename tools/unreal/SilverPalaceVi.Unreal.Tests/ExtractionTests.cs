namespace SilverPalaceVi.Unreal.Tests;

using System.Diagnostics;
using System.Text;
using System.Text.Json;
using CUE4Parse.UE4.Localization;
using CUE4Parse.UE4.Readers;
using CUE4Parse.UE4.Versions;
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

    private static void WriteFString(BinaryWriter writer, string value)
    {
        if (value.Any(character => character > 127))
        {
            writer.Write(-(value.Length + 1));
            writer.Write(Encoding.Unicode.GetBytes(value));
            writer.Write((ushort)0);
            return;
        }
        writer.Write(value.Length + 1);
        writer.Write(Encoding.ASCII.GetBytes(value));
        writer.Write((byte)0);
    }

    private static JsonElement RunSync(string sourceRoot, string workRoot)
    {
        var directory = new DirectoryInfo(AppContext.BaseDirectory);
        while (directory is not null && !File.Exists(Path.Combine(directory.FullName, "pyproject.toml")))
            directory = directory.Parent;
        if (directory is null) throw new DirectoryNotFoundException("Repository root not found.");

        var start = new ProcessStartInfo("uv")
        {
            WorkingDirectory = directory.FullName,
            UseShellExecute = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
        };
        start.ArgumentList.Add("run");
        start.ArgumentList.Add("silver-palace-vi");
        start.ArgumentList.Add("sync");
        start.ArgumentList.Add("--source-root");
        start.ArgumentList.Add(sourceRoot);
        start.ArgumentList.Add("--work-root");
        start.ArgumentList.Add(workRoot);
        using var process = Process.Start(start)!;
        var stdout = process.StandardOutput.ReadToEnd();
        var stderr = process.StandardError.ReadToEnd();
        Assert.True(process.WaitForExit(60_000), "Synthetic sync timed out.");
        Assert.True(process.ExitCode == 0, $"Synthetic sync failed: {stderr}");
        return JsonDocument.Parse(stdout).RootElement.Clone();
    }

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
    public void CueParser_DecodesProjectAuthoredSyntheticLocresBinary()
    {
        const string expectedNamespace = "synthetic.ui";
        const string expectedKey = "greeting";
        const string expectedText = "Xin chào, \"{Player}\"";
        using var stream = new MemoryStream();
        using (var writer = new BinaryWriter(stream, Encoding.UTF8, leaveOpen: true))
        {
            // Legacy locres: namespace count, namespace, key count, key, source hash, localized text.
            writer.Write(1u);
            WriteFString(writer, expectedNamespace);
            writer.Write(1u);
            WriteFString(writer, expectedKey);
            writer.Write(0u);
            WriteFString(writer, expectedText);
        }

        using var archive = new FByteArchive(
            "project-authored-synthetic.locres",
            stream.ToArray(),
            new VersionContainer(EGame.GAME_SilverPalace));
        var locres = new FTextLocalizationResource(archive);

        var namespaceEntry = Assert.Single(locres.Entries);
        Assert.Equal(expectedNamespace, namespaceEntry.Key.Str);
        var entry = Assert.Single(namespaceEntry.Value);
        Assert.Equal(expectedKey, entry.Key.Str);
        Assert.Equal(expectedText, entry.Value.LocalizedString);
        Assert.Equal(archive.Length, archive.Position);
    }

    [Theory]
    [InlineData("SilverPalace/Content/Localization/Game/en/Sub/Game.locres", "en")]
    [InlineData("SilverPalace/Content/Game/en/Game.locres", "unknown")]
    [InlineData("SilverPalace/Content/Localization/Game.locres", "unknown")]
    [InlineData("SilverPalace/Content/Localization/Game/Game.locres", "unknown")]
    public void Extract_UsesCultureOnlyFromLocalizationTargetLayout(string path, string expectedCulture)
    {
        var resource = Resource("culture.pak", path);
        using var session = new FakeArchiveSession(
            [new ArchiveDescriptor("culture.pak", true, false)],
            [resource],
            readLocres: _ => [new LocresEntry("ui", "key", "Synthetic text")]);
        var output = TestDirectory();

        try
        {
            Assert.Equal("PASS", CommandHandlers.ExtractLocres(session, output).Status);
            var document = ReadJson(Path.Combine(output, "culture.pak", path + ".json"));
            Assert.Equal(expectedCulture, document.GetProperty("culture").GetString());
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

    [Fact]
    public void Extract_ReportsPartialForMixedReadableAndMountedEncryptedArchives()
    {
        var readable = Resource("readable.pak");
        using var session = new FakeArchiveSession(
            [
                new ArchiveDescriptor("readable.pak", true, false),
                new ArchiveDescriptor("mounted-encrypted.pak", true, true),
            ],
            [readable],
            readLocres: _ => [new LocresEntry("ui", "key", "Synthetic text")]);
        var output = TestDirectory();

        try
        {
            var report = CommandHandlers.ExtractLocres(session, output);

            Assert.Equal("PARTIAL", report.Status);
            Assert.Equal(1, report.ParsedResources);
            Assert.Equal(1, report.EntryCount);
            Assert.Contains(report.Errors, error => error.Contains("mounted-encrypted.pak", StringComparison.Ordinal));
            Assert.True(File.Exists(Path.Combine(output, "readable.pak", ResourcePath + ".json")));
        }
        finally
        {
            if (Directory.Exists(output)) Directory.Delete(output, recursive: true);
        }
    }

    [Fact]
    public void Extract_RemovesStaleResourcesBeforeSync()
    {
        var first = Resource("sample.pak", "SilverPalace/Content/Localization/Game/en/A.locres");
        var second = Resource("sample.pak", "SilverPalace/Content/Localization/Game/en/B.locres");
        var archives = new[] { new ArchiveDescriptor("sample.pak", true, false) };
        IEnumerable<LocresEntry> Read(ResourceDescriptor resource) =>
            [new LocresEntry("ui", "key", $"Synthetic {Path.GetFileNameWithoutExtension(resource.Path)}")];
        var root = TestDirectory();
        var output = Path.Combine(root, "source", "decoded");
        var work = Path.Combine(root, "work", "text");
        var secondDecoded = Path.Combine(output, "sample.pak", second.Path + ".json");
        var secondWork = Path.Combine(work, "decoded", "sample.pak", second.Path + ".json");

        try
        {
            using (var session = new FakeArchiveSession(archives, [first, second], readLocres: Read))
                Assert.Equal("PASS", CommandHandlers.ExtractLocres(session, output).Status);
            Assert.Equal(2, RunSync(Path.Combine(root, "source"), work).GetProperty("added").GetInt32());

            using (var session = new FakeArchiveSession(archives, [first], readLocres: Read))
                Assert.Equal("PASS", CommandHandlers.ExtractLocres(session, output).Status);
            var sync = RunSync(Path.Combine(root, "source"), work);

            Assert.Equal(1, sync.GetProperty("orphaned").GetInt32());
            Assert.False(File.Exists(secondDecoded));
            Assert.Equal("orphaned", ReadJson(secondWork).GetProperty("entries")[0].GetProperty("status").GetString());
        }
        finally
        {
            if (Directory.Exists(root)) Directory.Delete(root, recursive: true);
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
    public void Program_RejectsInventoryReportOverlapWithoutModifyingInventory()
    {
        var root = TestDirectory();
        var game = Path.Combine(root, "game");
        var inventory = Path.Combine(root, "inventory.json");
        const string content = "{\"schema_version\":1,\"engine_profile\":\"GAME_SilverPalace\",\"packages\":[],\"resources\":[]}";
        Directory.CreateDirectory(game);
        File.WriteAllText(inventory, content);

        try
        {
            var exit = Program.Main([
                "extract-locres", "--game-root", game, "--inventory", inventory,
                "--output", Path.Combine(root, "decoded"), "--report", inventory,
            ]);

            Assert.Equal(2, exit);
            Assert.Equal(content, File.ReadAllText(inventory));
        }
        finally
        {
            if (Directory.Exists(root)) Directory.Delete(root, recursive: true);
        }
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public void Program_RejectsInventoryOrReportBeneathDecodedOutput(bool inventoryInside)
    {
        var root = TestDirectory();
        var game = Path.Combine(root, "game");
        var output = Path.Combine(root, "decoded");
        var inventory = inventoryInside ? Path.Combine(output, "inventory.json") : Path.Combine(root, "inventory.json");
        var report = inventoryInside ? Path.Combine(root, "report.json") : Path.Combine(output, "report.json");
        const string content = "{\"schema_version\":1,\"engine_profile\":\"GAME_SilverPalace\",\"packages\":[],\"resources\":[]}";
        Directory.CreateDirectory(game);
        Directory.CreateDirectory(Path.GetDirectoryName(inventory)!);
        File.WriteAllText(inventory, content);

        try
        {
            var exit = Program.Main([
                "extract-locres", "--game-root", game, "--inventory", inventory,
                "--output", output, "--report", report,
            ]);

            Assert.Equal(2, exit);
            Assert.Equal(content, File.ReadAllText(inventory));
            Assert.False(File.Exists(report));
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
