package dev.funami.drone;

import net.minecraft.network.RegistryFriendlyByteBuf;
import net.minecraft.network.codec.StreamCodec;
import net.minecraft.network.protocol.common.custom.CustomPacketPayload;

/** Client an Server: Controller weggelegt. */
public record StopPayload() implements CustomPacketPayload {
	public static final Type<StopPayload> TYPE = new Type<>(DroneMod.id("stop"));
	public static final StreamCodec<RegistryFriendlyByteBuf, StopPayload> CODEC = StreamCodec.unit(new StopPayload());

	@Override
	public Type<StopPayload> type() {
		return TYPE;
	}
}
