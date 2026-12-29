package dev.funami.drone.client;

import java.util.Collections;
import java.util.List;
import java.util.Set;
import java.util.WeakHashMap;

import com.mojang.blaze3d.platform.InputConstants;

import dev.funami.drone.Drone;
import dev.funami.drone.DroneMod;
import dev.funami.drone.StartPayload;
import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.client.keymapping.v1.KeyMappingHelper;
import net.fabricmc.fabric.api.client.networking.v1.ClientPlayNetworking;
import net.fabricmc.fabric.api.client.rendering.v1.ModelLayerRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.hud.HudElementRegistry;
import net.fabricmc.fabric.api.client.rendering.v1.hud.VanillaHudElements;
import net.minecraft.client.KeyMapping;
import net.minecraft.client.Minecraft;
import net.minecraft.client.renderer.entity.EntityRenderers;
import net.minecraft.resources.Identifier;
import net.minecraft.world.entity.Entity;

public class DroneModClient implements ClientModInitializer {
	static final KeyMapping RETURN_KEY = new KeyMapping("key.funami-drone.return", InputConstants.KEY_R, KeyMapping.Category.MISC);

	private static final List<Identifier> HIDDEN_WHILE_FLYING = List.of(
			VanillaHudElements.CROSSHAIR, VanillaHudElements.INFO_BAR, VanillaHudElements.INFO_BAR_FOREGROUND,
			VanillaHudElements.EXPERIENCE_LEVEL, VanillaHudElements.HELD_ITEM_TOOLTIP);

	private static final Set<Drone> HUMMING = Collections.newSetFromMap(new WeakHashMap<>());

	@Override
	public void onInitializeClient() {
		KeyMappingHelper.registerKeyMapping(RETURN_KEY);
		ModelLayerRegistry.registerModelLayer(DroneModel.LAYER, DroneModel::createLayer);
		EntityRenderers.register(DroneMod.DRONE, DroneRenderer::new);
		HudElementRegistry.addLast(DroneMod.id("camera"), CameraOverlay::draw);

		for (Identifier element : HIDDEN_WHILE_FLYING) {
			HudElementRegistry.replaceElement(element, original -> (graphics, deltaTracker) -> {
				if (!Pilot.isActive()) {
					original.extractRenderState(graphics, deltaTracker);
				}
			});
		}

		ClientPlayNetworking.registerGlobalReceiver(StartPayload.TYPE, (payload, context) -> Pilot.start(context.client(), payload));
		ClientTickEvents.START_CLIENT_TICK.register(Pilot::readControls);
		ClientTickEvents.END_CLIENT_TICK.register(client -> {
			Pilot.fly(client);
			startHumming(client);
		});
	}

	/** Jede fliegende Drohne in der Nähe summt. */
	private static void startHumming(Minecraft client) {
		if (client.level == null) {
			return;
		}

		for (Entity entity : client.level.entitiesForRendering()) {
			if (entity instanceof Drone drone) {
				if (!drone.isFlying()) {
					HUMMING.remove(drone);
				} else if (HUMMING.add(drone)) {
					client.getSoundManager().queueTickingSound(new DroneSound(drone));
				}
			}
		}
	}
}
