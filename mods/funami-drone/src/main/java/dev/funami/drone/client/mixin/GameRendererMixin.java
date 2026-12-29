package dev.funami.drone.client.mixin;

import dev.funami.drone.client.Pilot;
import net.minecraft.client.renderer.GameRenderer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

@Mixin(GameRenderer.class)
abstract class GameRendererMixin {
	@Inject(method = "renderItemInHand", at = @At("HEAD"), cancellable = true)
	private void funamiDrone$hideHand(CallbackInfo info) {
		if (Pilot.isActive()) {
			info.cancel();
		}
	}
}
