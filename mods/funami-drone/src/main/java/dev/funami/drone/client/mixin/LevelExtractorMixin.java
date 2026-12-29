package dev.funami.drone.client.mixin;

import com.llamalad7.mixinextras.injector.ModifyExpressionValue;

import dev.funami.drone.client.Pilot;
import net.minecraft.client.Minecraft;
import net.minecraft.client.renderer.extract.LevelExtractor;
import net.minecraft.world.entity.Entity;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;

/** Minecraft blendet den eigenen Spieler aus, wenn die Kamera woanders ist. Durch die Drohne will man sich aber sehen. */
@Mixin(LevelExtractor.class)
abstract class LevelExtractorMixin {
	@ModifyExpressionValue(method = "extractVisibleEntities",
			at = @At(value = "INVOKE", target = "Lnet/minecraft/client/Camera;entity()Lnet/minecraft/world/entity/Entity;", ordinal = 3))
	private Entity funamiDrone$showPilot(Entity cameraEntity) {
		return Pilot.isActive() ? Minecraft.getInstance().player : cameraEntity;
	}
}
