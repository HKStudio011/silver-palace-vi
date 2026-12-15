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

    public static InventoryReport Blocked(string error) => new()
    {
        Status = "BLOCKED",
        Archives = [],
        Resources = [],
        Errors = [error],
        CoverageLimits = ["Inventory did not complete; coverage is unknown."],
    };

    public static void WriteInventory(InventoryReport report, string output)
    {
        var fullPath = Path.GetFullPath(output);
        var parent = Path.GetDirectoryName(fullPath) ?? Directory.GetCurrentDirectory();
        Directory.CreateDirectory(parent);
        var json = JsonSerializer.Serialize(report, JsonOptions) + "\n";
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
