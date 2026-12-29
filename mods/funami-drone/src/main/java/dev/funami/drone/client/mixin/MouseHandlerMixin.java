package dev.funami.drone.client.mixin;

import com.llamalad7.mixinextras.injector.wrapoperation.Operation;
import com.llamalad7.mixinextras.injector.wrapoperation.WrapOperation;

import dev.funami.drone.client.Pilot;
import net.minecraft.client.MouseHandler;
import net.minecraft.client.player.LocalPlayer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;

@Mixin(MouseHandler.class)
abstract class MouseHandlerMixin {
	@WrapOperation(method = "turnPlayer", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/player/LocalPlayer;turn(DD)V"))
	private void funamiDrone$turnCamera(LocalPlayer player, double x, double y, Operation<Void> original) {
		if (Pilot.isActive()) {
			Pilot.turn(x, y);
		} else {
			original.call(player, x, y);
		}
	}
}
