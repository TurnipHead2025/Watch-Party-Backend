package com.watchparty.importer;

import java.nio.file.Path;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import com.watchparty.beat.Beat;
import com.watchparty.production.Production;
import com.watchparty.scene.Scene;

public class MarkdownProductionImporterTest {
    @TempDir
    Path temporaryDirectory;

    @Test
    public void importsProductionStructureInSceneAndBeatOrder() throws Exception {
        Path production = temporaryDirectory.resolve("Sample");
        writeBeat(production.resolve("02_Act_Two"), "S01_Finale.md", "Finale");
        writeBeat(production.resolve("01_Act_One"), "S10_Later.md", "Later");
        writeBeat(production.resolve("01_Act_One"), "S02_Second.md", "Second");
        writeBeat(production.resolve("01_Act_One"), "S01_First.md", "First");

        Production imported = new MarkdownProductionImporter()
                .importProduction(temporaryDirectory, "Sample");

        assertEquals("Sample", imported.getTitle());
        List<Scene> scenes = imported.getScenes();
        assertEquals(List.of("01_Act_One", "02_Act_Two"),
                scenes.stream().map(Scene::getTitle).toList());
        assertEquals(List.of(1, 2), scenes.stream().map(Scene::getSceneNumber).toList());

        List<Beat> firstSceneBeats = scenes.get(0).getBeats();
        assertEquals(List.of("First", "Second", "Later"),
                firstSceneBeats.stream().map(Beat::getContent).toList());
        assertEquals(List.of(1, 2, 3),
                firstSceneBeats.stream().map(Beat::getBeatNumber).toList());
        assertEquals(scenes.get(0), firstSceneBeats.get(0).getScene());
        assertEquals("Stage", firstSceneBeats.get(0).getSetLayout());
        assertEquals("Warm", firstSceneBeats.get(0).getLighting());
        assertEquals(1, scenes.get(1).getBeats().get(0).getBeatNumber());
    }

    private void writeBeat(Path sceneDirectory, String fileName, String content) throws Exception {
        java.nio.file.Files.createDirectories(sceneDirectory);
        java.nio.file.Files.writeString(sceneDirectory.resolve(fileName), """
                ---
                Set Layout: Stage
                Lighting: Warm
                Blocking Elements:
                ---

                ## Content
                %s
                """.formatted(content));
    }

    @Test
    public void importsLyricsSectionWhenContentSectionIsEmpty() throws Exception {
        Path actDirectory = temporaryDirectory.resolve("Example/Act1");
        java.nio.file.Files.createDirectories(actDirectory);
        java.nio.file.Files.writeString(actDirectory.resolve("S1_Example.md"), """
                ---
                Title: Example
                Set Layout: Simple stage
                Lighting: Warm
                Blocking Elements:
                ---

                ## Content

                ## Example Lyrics
                Original test dialogue.
                """);

        Production production = new MarkdownProductionImporter()
                .importProduction(temporaryDirectory, "Example");

        assertEquals("Original test dialogue.", production.getScenes().get(0).getBeats().get(0).getContent());
    }

    @Test
    public void importsSetLayoutLongerThan255Characters() throws Exception {
        Path actDirectory = temporaryDirectory.resolve("Example/Act1");
        java.nio.file.Files.createDirectories(actDirectory);
        String setLayout = "A".repeat(316);
        java.nio.file.Files.writeString(actDirectory.resolve("S1_Example.md"), """
                ---
                Set Layout: %s
                Lighting: Warm
                Blocking Elements:
                ---

                ## Content
                Test dialogue.
                """.formatted(setLayout));

        Production production = new MarkdownProductionImporter()
                .importProduction(temporaryDirectory, "Example");

        assertEquals(setLayout, production.getScenes().get(0).getBeats().get(0).getSetLayout());
    }
}
