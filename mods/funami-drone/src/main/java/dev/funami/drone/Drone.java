package dev.funami.drone;

import java.util.UUID;

import net.minecraft.core.UUIDUtil;
import net.minecraft.core.component.DataComponents;
import net.minecraft.network.chat.Component;
import net.minecraft.network.syncher.EntityDataAccessor;
import net.minecraft.network.syncher.EntityDataSerializers;
import net.minecraft.network.syncher.SynchedEntityData;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.util.Mth;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.InteractionResult;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.InterpolationHandler;
import net.minecraft.world.entity.LinearInterpolationHandler;
import net.minecraft.world.entity.MoverType;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.item.Items;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
import net.minecraft.world.phys.Vec3;

/** Die Drohne in der Welt. Fliegt sie niemand, sinkt sie langsam zu Boden und wartet. */
public class Drone extends Entity {
	/** 5 Minuten Flug. Im Sportmodus geht es doppelt so schnell leer. */
	public static final int MAX_CHARGE = 5 * 60 * 20;
	/** Reichweite des Controllers in Blöcken. */
	public static final int RANGE = 100;

	private static final int CHARGE_PER_REDSTONE = MAX_CHARGE / 5;
	private static final double SINK_SPEED = 0.15;
	private static final int NOBODY = -1;

	private static final EntityDataAccessor<Integer> PILOT = SynchedEntityData.defineId(Drone.class, EntityDataSerializers.INT);
	private static final EntityDataAccessor<Integer> CHARGE = SynchedEntityData.defineId(Drone.class, EntityDataSerializers.INT);

	/** Nur auf dem Client: Dieser Spieler hier fliegt sie, also nicht auf Positionen vom Server hören. */
	public boolean flownHere;

	/** Nur auf dem Client: Neigung beim Fliegen, für das Modell. */
	public Vec3 lean = Vec3.ZERO;
	public Vec3 leanOld = Vec3.ZERO;

	private UUID owner;

	public Drone(EntityType<? extends Drone> type, Level level) {
		super(type, level);
	}

	@Override
	protected void defineSynchedData(SynchedEntityData.Builder builder) {
		builder.define(PILOT, NOBODY);
		builder.define(CHARGE, MAX_CHARGE);
	}

	// ---------------------------------------------------------------- Zustand

	public int getCharge() {
		return entityData.get(CHARGE);
	}

	void setCharge(int charge) {
		entityData.set(CHARGE, Mth.clamp(charge, 0, MAX_CHARGE));
	}

	/** Aufgerundet, damit 0 % wirklich leer heißt. */
	public static int percent(int charge) {
		return Mth.ceil(100.0F * charge / MAX_CHARGE);
	}

	void setPilot(Player player) {
		entityData.set(PILOT, player == null ? NOBODY : player.getId());
	}

	public boolean isFlying() {
		return entityData.get(PILOT) != NOBODY;
	}

	public boolean isFlownBy(Player player) {
		return entityData.get(PILOT) == player.getId();
	}

	void setOwner(Player player) {
		owner = player == null ? null : player.getUUID();
	}

	boolean isOwnedBy(Player player) {
		return player.getUUID().equals(owner);
	}

	public boolean touchesLiquid() {
		return level().containsAnyLiquid(getBoundingBox());
	}

	// ---------------------------------------------------------------- Bewegung

	/** Nur auf dem Client: Ab hier bewegt dieser Spieler die Drohne. */
	public void takeOver(Vec3 pos) {
		flownHere = true;

		if (getInterpolation() instanceof LinearInterpolationHandler interpolation) {
			interpolation.cancel();
		}

		snapTo(pos);
	}

	@Override
	public void tick() {
		super.tick();

		if (level() instanceof ServerLevel level) {
			if (!isFlying()) {
				move(MoverType.SELF, new Vec3(0.0, -SINK_SPEED, 0.0));
			}

			if (touchesLiquid()) {
				crash(level);
			}
		} else {
			leanOld = lean;
			lean = lean.lerp(isFlying() ? position().subtract(xo, yo, zo) : Vec3.ZERO, 0.3);
		}
	}

	@Override
	protected InterpolationHandler createInterpolationHandler() {
		return LinearInterpolationHandler.create(this, 3);
	}

	@Override
	protected boolean isLocalClientAuthoritative() {
		return flownHere;
	}

	@Override
	public boolean isClientAuthoritative() {
		return isFlying();
	}

	@Override
	public float getViewYRot(float partialTicks) {
		return flownHere ? getYRot() : super.getViewYRot(partialTicks);
	}

	@Override
	public float getViewXRot(float partialTicks) {
		return flownHere ? getXRot() : super.getViewXRot(partialTicks);
	}

	@Override
	public boolean isPushedByFluid() {
		return false;
	}

	@Override
	protected MovementEmission getMovementEmission() {
		return MovementEmission.NONE;
	}

	// ---------------------------------------------------------------- Anfassen, aufladen, kaputt gehen

	@Override
	public boolean isPickable() {
		return !isRemoved();
	}

	@Override
	public InteractionResult interact(Player player, InteractionHand hand, Vec3 location) {
		ItemStack stack = player.getItemInHand(hand);

		if (stack.is(DroneMod.CONTROLLER) || isFlying()) {
			return InteractionResult.PASS;
		}

		if (stack.is(Items.REDSTONE) && getCharge() < MAX_CHARGE) {
			if (player instanceof ServerPlayer serverPlayer) {
				setCharge(getCharge() + CHARGE_PER_REDSTONE);
				stack.consume(1, player);
				playSound(SoundEvents.BEACON_POWER_SELECT, 0.4F, 1.6F);
				serverPlayer.sendOverlayMessage(Component.translatable("funami-drone.battery", percent(getCharge())));
			}

			return InteractionResult.SUCCESS;
		}

		if (stack.isEmpty() && player.isSecondaryUseActive()) {
			if (!level().isClientSide()) {
				player.setItemInHand(hand, asItem());
				discard();
			}

			return InteractionResult.SUCCESS;
		}

		if (hand == InteractionHand.MAIN_HAND && player instanceof ServerPlayer serverPlayer) {
			serverPlayer.sendOverlayMessage(Component.translatable("funami-drone.battery", percent(getCharge())));
		}

		return InteractionResult.PASS;
	}

	@Override
	public boolean hurtServer(ServerLevel level, DamageSource source, float damage) {
		if (isRemoved() || isInvulnerableToBase(source)) {
			return false;
		}

		if (source.getEntity() instanceof Player player && player.getAbilities().instabuild) {
			discard();
		} else {
			crash(level);
		}

		return true;
	}

	/** Die Drohne fällt als Item herunter. Akku und Name bleiben erhalten. */
	void crash(ServerLevel level) {
		if (!isRemoved()) {
			if (level.getEntity(entityData.get(PILOT)) instanceof ServerPlayer pilot) {
				pilot.sendOverlayMessage(Component.translatable("funami-drone.message.crashed", getBlockX(), getBlockY(), getBlockZ()));
			}

			playSound(SoundEvents.IRON_GOLEM_DAMAGE, 0.7F, 1.7F);
			spawnAtLocation(level, asItem());
			discard();
		}
	}

	private ItemStack asItem() {
		ItemStack stack = new ItemStack(DroneMod.DRONE_ITEM);

		if (getCharge() < MAX_CHARGE) {
			stack.set(DroneMod.CHARGE, getCharge());
		}

		stack.set(DataComponents.CUSTOM_NAME, getCustomName());
		return stack;
	}

	@Override
	public ItemStack getPickResult() {
		return new ItemStack(DroneMod.DRONE_ITEM);
	}

	@Override
	protected void addAdditionalSaveData(ValueOutput output) {
		output.putInt("charge", getCharge());
		output.storeNullable("owner", UUIDUtil.CODEC, owner);
	}

	@Override
	protected void readAdditionalSaveData(ValueInput input) {
		setCharge(input.getIntOr("charge", MAX_CHARGE));
		owner = input.read("owner", UUIDUtil.CODEC).orElse(null);
	}
}
