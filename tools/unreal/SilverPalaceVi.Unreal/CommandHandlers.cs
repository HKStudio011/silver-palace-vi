namespace SilverPalaceVi.Unreal;

using System.Text;
using System.Text.Json;

public static class CommandHandlers
{
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        WriteIndented = true,
    };

    public static InventoryReport BuildInventory(IArchiveSession session)
    {
        var archives = session.Archives
            .OrderBy(archive => archive.Name, StringComparer.Ordinal)
            .ThenBy(archive => archive.Mounted)
            .ToArray();
        var resources = session.Resources
            .OrderBy(resource => resource.Container, StringComparer.Ordinal)
            .ThenBy(resource => resource.Path, StringComparer.Ordinal)
            .ToArray();
        var errors = new List<string>();

        if (archives.Length == 0)
            errors.Add("No Unreal archives were discovered.");
        foreach (var archive in archives.Where(archive => !archive.Mounted))
            errors.Add($"Archive {archive.Name} could not be mounted; no key was submitted.");
        if (session.RequiredKeyCount > 0)
            errors.Add($"Encryption keys required: {session.RequiredKeyCount}; no keys were submitted.");
        foreach (var archive in archives.Where(archive => archive is { Mounted: true, Encrypted: true }))
            errors.Add($"Mounted archive {archive.Name} is encrypted.");
        foreach (var container in resources.Where(resource => resource.Encrypted)
                     .Select(resource => resource.Container).Distinct(StringComparer.Ordinal))
            errors.Add($"Encrypted resources remain in {container}.");

        var mountedCount = archives.Count(archive => archive.Mounted);
        var status = mountedCount == 0
            ? "BLOCKED"
            : errors.Count == 0 ? "PASS" : "PARTIAL";

        return new InventoryReport
        {
            Status = status,
            Archives = archives,
            Resources = resources,
            Errors = errors,
            CoverageLimits =
            [
                "Only archive metadata and .locres entries inside mounted archives are inventoried.",
                "No text extraction, StringTable/DataTable coverage, loose-file coverage or dynamic-text coverage is implied.",
            ],
            RequiredKeyCount = session.RequiredKeyCount,
        };
    }

    public static ExtractionReport ExtractLocres(IArchiveSession session, string output)
    {
        output = Path.GetFullPath(output);
        var resources = session.Resources
            .Where(resource => resource.Path.EndsWith(".locres", StringComparison.OrdinalIgnoreCase))
            .OrderBy(resource => resource.Container, StringComparer.Ordinal)
            .ThenBy(resource => resource.Path, StringComparer.Ordinal)
            .ToArray();
        var errors = new List<string>();
        var coverageLimits = new List<string>
        {
            "Only .locres resources are supported; StringTable/DataTable, loose-file and dynamic-text coverage is not included.",
        };
        if (resources.Length == 0)
        {
            errors.Add("No .locres resources were discovered.");
            coverageLimits.Add("No .locres resources were available for extraction.");
        }
        if (session.RequiredKeyCount > 0)
            errors.Add($"Encryption keys required: {session.RequiredKeyCount}; no keys were submitted.");
        foreach (var archive in session.Archives.Where(archive => !archive.Mounted))
            errors.Add($"Archive {archive.Name} could not be mounted; no key was submitted.");
        foreach (var archive in session.Archives.Where(archive => archive is { Mounted: true, Encrypted: true }))
            errors.Add($"Mounted archive {archive.Name} is encrypted.");

        RemovePriorDecodedOutputs(output, errors);
        var reservedOutputs = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var parsedResources = 0;
        var entryCount = 0;
        foreach (var resource in resources)
        {
            string target;
            try
            {
                target = ResolveDecodedTarget(output, resource);
                if (!reservedOutputs.Add(target))
                    throw new InvalidDataException($"Output collision for {resource.Container}:{resource.Path}.");
                if (resource.Encrypted)
                    throw new InvalidDataException("Resource is encrypted; no key was submitted.");
            }
            catch (Exception error)
            {
                errors.Add($"{resource.Container}:{resource.Path}: {error.Message}");
                continue;
            }

            try
            {
                // A failed re-extraction must not leave a stale decoded success behind.
                if (File.Exists(target)) File.Delete(target);
                var entries = session.ReadLocres(resource).ToArray();
                if (entries.Any(entry => entry.Namespace is null || entry.Key is null || entry.Text is null))
                    throw new InvalidDataException("Resource contains a null namespace, key or text.");
                entries = entries
                    .OrderBy(entry => entry.Namespace, StringComparer.Ordinal)
                    .ThenBy(entry => entry.Key, StringComparer.Ordinal)
                    .ToArray();
                var identities = new HashSet<(string Namespace, string Key)>();
                foreach (var entry in entries)
                    if (!identities.Add((entry.Namespace, entry.Key)))
                        throw new InvalidDataException($"Duplicate namespace/key {entry.Namespace}:{entry.Key}.");

                var document = new DecodedLocres
                {
                    Container = resource.Container,
                    ResourcePath = resource.Path,
                    Culture = CultureFromPath(resource.Path),
                    Entries = entries,
                };
                WriteJson(document, target);
                parsedResources++;
                entryCount += entries.Length;
            }
            catch (Exception error)
            {
                errors.Add($"{resource.Container}:{resource.Path}: {error.Message}");
            }
        }

        if (parsedResources > 0 && entryCount == 0)
            coverageLimits.Add("Parsed .locres resources contained no text entries.");
        var status = parsedResources == 0
            ? "BLOCKED"
            : errors.Count == 0 && parsedResources == resources.Length && entryCount > 0
                ? "PASS"
                : "PARTIAL";
        return new ExtractionReport
        {
            Status = status,
            Resources = resources,
            ParsedResources = parsedResources,
            EntryCount = entryCount,
            Errors = errors,
            CoverageLimits = coverageLimits,
        };
    }

    public static InventoryReport Blocked(string error) => new()
    {
        Status = "BLOCKED",
        Archives = [],
        Resources = [],
        Errors = [error],
        CoverageLimits = ["Inventory did not complete; coverage is unknown."],
    };

    public static ExtractionReport BlockedExtraction(string error) => new()
    {
        Status = "BLOCKED",
        Resources = [],
        Errors = [error],
        CoverageLimits =
        [
            "Extraction did not complete; coverage is unknown.",
            "Only .locres resources are supported; StringTable/DataTable coverage is not included.",
        ],
    };

    public static void WriteInventory(InventoryReport report, string output) => WriteJson(report, output);

    public static void WriteExtraction(ExtractionReport report, string output) => WriteJson(report, output);

    private static void RemovePriorDecodedOutputs(string output, List<string> errors)
    {
        if (!Directory.Exists(output)) return;
        string[] candidates;
        try
        {
            candidates = Directory.GetFiles(output, "*.locres.json", SearchOption.AllDirectories);
        }
        catch (Exception error)
        {
            errors.Add($"Prior decoded outputs could not be enumerated: {error.Message}");
            return;
        }

        foreach (var candidate in candidates)
        {
            try
            {
                if (Program.IsLink(candidate))
                {
                    File.Delete(candidate);
                    continue;
                }
                var resolved = Program.ResolveExistingLinks(candidate);
                if (!Program.IsInside(output, resolved))
                    throw new ArgumentException("Prior decoded output resolves outside the approved source root.");
                File.Delete(resolved);
            }
            catch (Exception error)
            {
                errors.Add($"Prior decoded output {candidate} could not be removed: {error.Message}");
            }
        }
    }

    private static string ResolveDecodedTarget(string output, ResourceDescriptor resource)
    {
        ValidateContainer(resource.Container);
        ValidateResourcePath(resource.Path);
        var candidate = Path.Combine(
            output,
            resource.Container,
            resource.Path.Replace('/', Path.DirectorySeparatorChar) + ".json");
        if (Program.IsLink(candidate))
            throw new ArgumentException("Decoded output must not be a link.");
        var resolved = Program.ResolveExistingLinks(candidate);
        if (!Program.IsInside(output, resolved))
            throw new ArgumentException("Decoded output must remain inside the approved source root.");
        return resolved;
    }

    private static void ValidateContainer(string container)
    {
        if (string.IsNullOrEmpty(container) || container is "." or ".." ||
            container.Contains('/') || container.Contains('\\') || container.Contains(':') ||
            container.Contains('\0') || container.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0 ||
            container.EndsWith(' ') || container.EndsWith('.'))
            throw new ArgumentException($"Unsafe container name: {container}.");
    }

    private static void ValidateResourcePath(string path)
    {
        if (string.IsNullOrEmpty(path) || Path.IsPathRooted(path) ||
            path.Contains('\\') || path.Contains(':') || path.Contains('\0') ||
            path.Split('/').Any(segment => segment.Length == 0 || segment is "." or ".."))
            throw new ArgumentException($"Unsafe resource path: {path}.");
    }

    private static string CultureFromPath(string path)
    {
        var segments = path.Split('/');
        var localization = Array.FindLastIndex(
            segments, segment => segment.Equals("Localization", StringComparison.OrdinalIgnoreCase));
        return localization >= 0 && segments.Length - localization >= 4
            ? segments[localization + 2]
            : "unknown";
    }

    private static void WriteJson<T>(T value, string output)
    {
        var fullPath = Path.GetFullPath(output);
        if (Program.IsLink(fullPath))
            throw new ArgumentException("JSON output must not be a link.");
        var parent = Path.GetDirectoryName(fullPath) ?? Directory.GetCurrentDirectory();
        Directory.CreateDirectory(parent);
        var json = JsonSerializer.Serialize(value, JsonOptions) + "\n";
        var temporary = Path.Combine(parent, $".{Path.GetFileName(fullPath)}.{Guid.NewGuid():N}.tmp");
        try
        {
            File.WriteAllText(temporary, json, new UTF8Encoding(false));
            // Rename over the directory entry instead of following an existing output link.
            File.Move(temporary, fullPath, overwrite: true);
        }
        finally
        {
            if (File.Exists(temporary)) File.Delete(temporary);
        }
    }
}
