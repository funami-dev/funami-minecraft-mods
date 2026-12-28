package dev.funami.coords;

import com.mojang.blaze3d.platform.InputConstants;

import net.fabricmc.api.ClientModInitializer;
import net.fabricmc.fabric.api.client.event.lifecycle.v1.ClientTickEvents;
import net.fabricmc.fabric.api.client.keymapping.v1.KeyMappingHelper;
import net.fabricmc.fabric.api.client.rendering.v1.hud.HudElementRegistry;
import net.minecraft.client.DeltaTracker;
import net.minecraft.client.KeyMapping;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphicsExtractor;
import net.minecraft.core.BlockPos;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.Identifier;

/** Zeigt Koordinaten und Blickrichtung oben links. Taste H schaltet um. */
public class CoordsMod implements ClientModInitializer {
	private static final int WHITE = 0xFFFFFFFF;

	private static boolean visible = true;

	@Override
	public void onInitializeClient() {
		KeyMapping toggleKey = KeyMappingHelper.registerKeyMapping(
				new KeyMapping("key.funami-coords.toggle", InputConstants.KEY_H, KeyMapping.Category.MISC));

		ClientTickEvents.END_CLIENT_TICK.register(client -> {
			while (toggleKey.consumeClick()) {
				visible = !visible;
			}
		});

		HudElementRegistry.addLast(Identifier.fromNamespaceAndPath("funami-coords", "coords"), CoordsMod::draw);
	}

	private static void draw(GuiGraphicsExtractor graphics, DeltaTracker deltaTracker) {
		Minecraft client = Minecraft.getInstance();

		// Bei offenem F3-Bildschirm ausblenden, dort stehen die Koordinaten schon.
		if (!visible || client.player == null || client.getDebugOverlay().showDebugScreen()) {
			return;
		}

		BlockPos pos = client.player.blockPosition();
		Component direction = Component.translatable("funami-coords.direction." + client.player.getDirection().getName());
		Component text = Component.literal(pos.getX() + " / " + pos.getY() + " / " + pos.getZ() + "  ").append(direction);
		graphics.text(client.font, text, 4, 4, WHITE);
	}
}
