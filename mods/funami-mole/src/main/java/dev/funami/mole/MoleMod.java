package dev.funami.mole;

import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.biome.v1.BiomeModifications;
import net.fabricmc.fabric.api.biome.v1.BiomeSelectors;
import net.fabricmc.fabric.api.creativetab.v1.CreativeModeTabEvents;
import net.fabricmc.fabric.api.object.builder.v1.entity.FabricDefaultAttributeRegistry;
import net.minecraft.core.Registry;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.tags.BlockTags;
import net.minecraft.tags.TagKey;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.entity.SpawnPlacementTypes;
import net.minecraft.world.entity.SpawnPlacements;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.SpawnEggItem;
import net.minecraft.world.level.biome.Biomes;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.SoundType;
import net.minecraft.world.level.block.state.BlockBehaviour;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.material.MapColor;

/** Der Maulwurf: gräbt 1x1-Tunnel, wirft Hügel auf und kommt vor allem nachts heraus. */
public class MoleMod implements ModInitializer {
	/** Blöcke, durch die sich der Maulwurf graben darf. */
	public static final TagKey<Block> DIGGABLE = TagKey.create(Registries.BLOCK, id("diggable"));

	private static final ResourceKey<Block> MOLEHILL_KEY = ResourceKey.create(Registries.BLOCK, id("molehill"));
	public static final Block MOLEHILL = Registry.register(BuiltInRegistries.BLOCK, MOLEHILL_KEY,
			new MolehillBlock(BlockBehaviour.Properties.of()
					.setId(MOLEHILL_KEY)
					.mapColor(MapColor.DIRT)
					.strength(0.4F)
					.sound(SoundType.ROOTED_DIRT)
					.noOcclusion()
					.forceSolidOn()));

	private static final ResourceKey<EntityType<?>> MOLE_KEY = ResourceKey.create(Registries.ENTITY_TYPE, id("mole"));
	public static final EntityType<Mole> MOLE = Registry.register(BuiltInRegistries.ENTITY_TYPE, MOLE_KEY,
			EntityType.Builder.of(Mole::new, MobCategory.CREATURE)
					.sized(0.6F, 0.4F)
					.eyeHeight(0.25F)
					.clientTrackingRange(8)
					.noLootTable()
					.build(MOLE_KEY));

	private static final ResourceKey<Item> SPAWN_EGG_KEY = ResourceKey.create(Registries.ITEM, id("mole_spawn_egg"));
	public static final Item SPAWN_EGG = Registry.register(BuiltInRegistries.ITEM, SPAWN_EGG_KEY,
			new SpawnEggItem(new Item.Properties().setId(SPAWN_EGG_KEY).spawnEgg(MOLE)));

	@Override
	public void onInitialize() {
		FabricDefaultAttributeRegistry.register(MOLE, Mole.createAttributes());

		SpawnPlacements.register(MOLE, SpawnPlacementTypes.ON_GROUND, Heightmap.Types.MOTION_BLOCKING_NO_LEAVES,
				(type, level, reason, pos, random) -> level.getBlockState(pos.below()).is(BlockTags.ANIMALS_SPAWNABLE_ON));
		BiomeModifications.addSpawn(
				BiomeSelectors.includeByKey(Biomes.PLAINS, Biomes.SUNFLOWER_PLAINS, Biomes.MEADOW,
						Biomes.FOREST, Biomes.FLOWER_FOREST, Biomes.BIRCH_FOREST),
				MobCategory.CREATURE, MOLE, 6, 1, 2);

		CreativeModeTabEvents.modifyOutputEvent(
				ResourceKey.create(Registries.CREATIVE_MODE_TAB, Identifier.withDefaultNamespace("spawn_eggs"))
		).register(output -> output.accept(SPAWN_EGG));
	}

	public static Identifier id(String path) {
		return Identifier.fromNamespaceAndPath("funami-mole", path);
	}
}
