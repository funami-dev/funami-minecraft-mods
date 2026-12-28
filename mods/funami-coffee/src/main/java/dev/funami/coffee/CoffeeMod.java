package dev.funami.coffee;

import java.util.function.Function;

import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.creativetab.v1.CreativeModeTabEvents;
import net.minecraft.core.Registry;
import net.minecraft.core.component.DataComponents;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.item.Item;
import net.minecraft.world.item.component.Consumables;

/** Tasse und Kaffee. Kaffee trinken heilt ein halbes Herz, die leere Tasse bleibt übrig. */
public class CoffeeMod implements ModInitializer {
	public static final Item CUP = register("cup", Item::new, new Item.Properties().stacksTo(16));

	public static final Item COFFEE = register("coffee", CoffeeItem::new, new Item.Properties()
			.stacksTo(16)
			.component(DataComponents.CONSUMABLE, Consumables.DEFAULT_DRINK)
			.usingConvertsTo(CUP));

	@Override
	public void onInitialize() {
		CreativeModeTabEvents.modifyOutputEvent(
				ResourceKey.create(Registries.CREATIVE_MODE_TAB, Identifier.withDefaultNamespace("food_and_drinks"))
		).register(output -> {
			output.accept(CUP);
			output.accept(COFFEE);
		});
	}

	private static Item register(String name, Function<Item.Properties, Item> factory, Item.Properties properties) {
		ResourceKey<Item> key = ResourceKey.create(Registries.ITEM, Identifier.fromNamespaceAndPath("funami-coffee", name));
		return Registry.register(BuiltInRegistries.ITEM, key, factory.apply(properties.setId(key)));
	}
}
