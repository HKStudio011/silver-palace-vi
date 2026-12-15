namespace SilverPalaceVi.Unreal;

using System.Text;
using System.Text.Json;

public static class Program
{
    public static int Main(string[] args)
    {
        Console.OutputEncoding = Encoding.UTF8;
        Console.InputEncoding = Encoding.UTF8;
        if (args.Length == 5 && args[0] == "inventory" && args[1] == "--game-root" && args[3] == "--output")
            return RunInventory(args);
        if (args.Length == 9 && args[0] == "extract-locres" && args[1] == "--game-root" &&
            args[3] == "--inventory" && args[5] == "--output" && args[7] == "--report")
            return RunExtraction(args);

        Console.Error.WriteLine("usage: SilverPalaceVi.Unreal inventory --game-root <path> --output <report.json>");
        Console.Error.WriteLine("usage: SilverPalaceVi.Unreal extract-locres --game-root <path> --inventory <report.json> --output <source/decoded> --report <extraction-report.json>");
        return 2;
    }

    private static int RunInventory(string[] args)
    {
        string gameRoot;
        string output;
        try
        {
            gameRoot = ResolveGameRoot(args[2]);
            output = ResolveOutput(args[4], gameRoot);
        }
        catch (Exception error) when (IsInputError(error))
        {
            Console.Error.WriteLine($"error: {error.Message}");
            return 2;
        }

        try
        {
            using var session = new CueArchiveSession(gameRoot);
            var report = CommandHandlers.BuildInventory(session);
            CommandHandlers.WriteInventory(report, output);
            return report.Status == "PASS" ? 0 : 1;
        }
        catch (Exception error)
        {
            try
            {
                CommandHandlers.WriteInventory(CommandHandlers.Blocked(error.Message), output);
            }
            catch (Exception writeError)
            {
                Console.Error.WriteLine($"error: {writeError.Message}");
                return 2;
            }
            Console.Error.WriteLine($"error: {error.Message}");
            return 1;
        }
    }

    private static int RunExtraction(string[] args)
    {
        string gameRoot;
        string inventory;
        string output;
        string reportPath;
        try
        {
            gameRoot = ResolveGameRoot(args[2]);
            inventory = Path.GetFullPath(args[4]);
            if (!File.Exists(inventory))
                throw new FileNotFoundException("Inventory report does not exist.");
            inventory = ResolveExistingLinks(inventory);
            ValidateInventory(inventory);
            output = ResolveOutput(args[6], gameRoot);
            if (File.Exists(output))
                throw new ArgumentException("Decoded output must be a directory.");
            reportPath = ResolveOutput(args[8], gameRoot);
            if (inventory.Equals(reportPath, StringComparison.OrdinalIgnoreCase))
                throw new ArgumentException("Inventory and extraction report paths must differ.");
            if (PathsOverlap(output, inventory) || PathsOverlap(output, reportPath))
                throw new ArgumentException("Inventory and report paths must be outside the decoded output tree.");
        }
        catch (Exception error) when (IsInputError(error))
        {
            Console.Error.WriteLine($"error: {error.Message}");
            return 2;
        }

        try
        {
            using var session = new CueArchiveSession(gameRoot);
            var report = CommandHandlers.ExtractLocres(session, output);
            CommandHandlers.WriteExtraction(report, reportPath);
            return report.Status == "PASS" ? 0 : 1;
        }
        catch (Exception error)
        {
            try
            {
                CommandHandlers.WriteExtraction(CommandHandlers.BlockedExtraction(error.Message), reportPath);
            }
            catch (Exception writeError)
            {
                Console.Error.WriteLine($"error: {writeError.Message}");
                return 2;
            }
            Console.Error.WriteLine($"error: {error.Message}");
            return 1;
        }
    }

    private static string ResolveGameRoot(string path)
    {
        var gameRoot = Path.GetFullPath(path);
        if (!Directory.Exists(gameRoot))
            throw new DirectoryNotFoundException("Game root does not exist.");
        return ResolveExistingLinks(gameRoot);
    }

    private static string ResolveOutput(string path, string gameRoot)
    {
        var output = Path.GetFullPath(path);
        if (IsLink(output))
            throw new ArgumentException("Output must not be a link.");
        output = ResolveExistingLinks(output);
        if (IsInside(gameRoot, output))
            throw new ArgumentException("Output must be outside the game root.");
        return output;
    }

    private static void ValidateInventory(string path)
    {
        using var document = JsonDocument.Parse(File.ReadAllText(path));
        var root = document.RootElement;
        if (root.ValueKind != JsonValueKind.Object ||
            !root.TryGetProperty("schema_version", out var version) ||
            version.ValueKind != JsonValueKind.Number || !version.TryGetInt32(out var schemaVersion) || schemaVersion != 1 ||
            !root.TryGetProperty("engine_profile", out var profile) ||
            profile.ValueKind != JsonValueKind.String || profile.GetString() != "GAME_SilverPalace" ||
            !root.TryGetProperty("packages", out var packages) || packages.ValueKind != JsonValueKind.Array ||
            !root.TryGetProperty("resources", out var resources) || resources.ValueKind != JsonValueKind.Array)
            throw new ArgumentException("Inventory report is invalid.");
    }

    private static bool IsInputError(Exception error) =>
        error is ArgumentException or IOException or UnauthorizedAccessException or NotSupportedException or JsonException;

    internal static bool IsLink(string path)
    {
        try
        {
            return (File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0;
        }
        catch (Exception error) when (error is FileNotFoundException or DirectoryNotFoundException)
        {
            return false;
        }
    }

    internal static string ResolveExistingLinks(string path)
    {
        var fullPath = Path.GetFullPath(path);
        var root = Path.GetPathRoot(fullPath) ?? string.Empty;
        var resolved = root;
        foreach (var segment in fullPath[root.Length..].Split(
                     [Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar],
                     StringSplitOptions.RemoveEmptyEntries))
        {
            resolved = Path.Combine(resolved, segment);
            if (Directory.Exists(resolved))
            {
                var directory = new DirectoryInfo(resolved);
                if (directory.LinkTarget is not null)
                    resolved = directory.ResolveLinkTarget(true)?.FullName ?? resolved;
            }
            else if (File.Exists(resolved))
            {
                var file = new FileInfo(resolved);
                if (file.LinkTarget is not null)
                    resolved = file.ResolveLinkTarget(true)?.FullName ?? resolved;
            }
        }
        return resolved;
    }

    private static bool PathsOverlap(string first, string second) =>
        IsInside(first, second) || IsInside(second, first);

    internal static bool IsInside(string gameRoot, string output)
    {
        var relative = Path.GetRelativePath(gameRoot, output);
        return relative == "." || (!Path.IsPathRooted(relative) &&
            !relative.Equals("..", StringComparison.Ordinal) &&
            !relative.StartsWith(".." + Path.DirectorySeparatorChar, StringComparison.Ordinal) &&
            !relative.StartsWith(".." + Path.AltDirectorySeparatorChar, StringComparison.Ordinal));
    }
}
