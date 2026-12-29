package dev.funami.drone;

import java.util.function.Function;

import com.mojang.serialization.Codec;

import net.fabricmc.api.ModInitializer;
import net.fabricmc.fabric.api.creativetab.v1.CreativeModeTabEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerLifecycleEvents;
import net.fabricmc.fabric.api.event.lifecycle.v1.ServerTickEvents;
import net.fabricmc.fabric.api.networking.v1.PayloadTypeRegistry;
import net.fabricmc.fabric.api.networking.v1.ServerPlayNetworking;
import net.minecraft.core.Registry;
import net.minecraft.core.component.DataComponentType;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.network.codec.ByteBufCodecs;
import net.minecraft.resources.Identifier;
import net.minecraft.resources.ResourceKey;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.MobCategory;
import net.minecraft.world.item.Item;

/** Eine Drohne mit Kamera und der Controller, mit dem man sie fliegt. */
public class DroneMod implements ModInitializer {
	/** Restlicher Akku in Ticks. Fehlt der Wert am Item, ist der Akku voll. */
	public static final DataComponentType<Integer> CHARGE = Registry.register(BuiltInRegistries.DATA_COMPONENT_TYPE, id("charge"),
			new DataComponentType.Builder<Integer>()
					.persistent(Codec.intRange(0, Drone.MAX_CHARGE))
					.networkSynchronized(ByteBufCodecs.VAR_INT)
					.build());

	private static final ResourceKey<EntityType<?>> DRONE_KEY = ResourceKey.create(Registries.ENTITY_TYPE, id("drone"));
	public static final EntityType<Drone> DRONE = Registry.register(BuiltInRegistries.ENTITY_TYPE, DRONE_KEY,
			EntityType.Builder.<Drone>of(Drone::new, MobCategory.MISC)
					.sized(0.6F, 0.35F)
					.eyeHeight(0.15F)
					.clientTrackingRange(8)
					.updateInterval(2)
					.fireImmune()
					.noLootTable()
					.build(DRONE_KEY));

	public static final Item DRONE_ITEM = register("drone", DroneItem::new, new Item.Properties().stacksTo(1).fireResistant());
	public static final Item CONTROLLER = register("controller", ControllerItem::new, new Item.Properties().stacksTo(1));

	@Override
	public void onInitialize() {
		PayloadTypeRegistry.clientboundPlay().register(StartPayload.TYPE, StartPayload.CODEC);
		PayloadTypeRegistry.serverboundPlay().register(FlyPayload.TYPE, FlyPayload.CODEC);
		PayloadTypeRegistry.serverboundPlay().register(StopPayload.TYPE, StopPayload.CODEC);

		ServerPlayNetworking.registerGlobalReceiver(FlyPayload.TYPE, (payload, context) -> Flights.fly(context.player(), payload));
		ServerPlayNetworking.registerGlobalReceiver(StopPayload.TYPE, (payload, context) -> Flights.stop(context.player()));
		ServerTickEvents.END_SERVER_TICK.register(server -> Flights.tick());
		ServerLifecycleEvents.SERVER_STOPPED.register(server -> Flights.clear());

		CreativeModeTabEvents.modifyOutputEvent(
				ResourceKey.create(Registries.CREATIVE_MODE_TAB, Identifier.withDefaultNamespace("tools_and_utilities"))
		).register(output -> {
			output.accept(DRONE_ITEM);
			output.accept(CONTROLLER);
		});
	}

	private static Item register(String name, Function<Item.Properties, Item> factory, Item.Properties properties) {
		ResourceKey<Item> key = ResourceKey.create(Registries.ITEM, id(name));
		return Registry.register(BuiltInRegistries.ITEM, key, factory.apply(properties.setId(key)));
	}

	public static Identifier id(String path) {
		return Identifier.fromNamespaceAndPath("funami-drone", path);
	}
}
