package dev.funami.mole;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Deque;
import java.util.List;

import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.particles.BlockParticleOption;
import net.minecraft.core.particles.ParticleTypes;
import net.minecraft.network.syncher.EntityDataAccessor;
import net.minecraft.network.syncher.EntityDataSerializers;
import net.minecraft.network.syncher.SynchedEntityData;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.sounds.SoundEvent;
import net.minecraft.sounds.SoundEvents;
import net.minecraft.world.damagesource.DamageSource;
import net.minecraft.world.entity.EntitySelector;
import net.minecraft.world.entity.EntityType;
import net.minecraft.world.entity.Mob;
import net.minecraft.world.entity.PathfinderMob;
import net.minecraft.world.entity.ai.attributes.AttributeSupplier;
import net.minecraft.world.entity.ai.attributes.Attributes;
import net.minecraft.world.entity.ai.goal.FloatGoal;
import net.minecraft.world.entity.ai.goal.Goal;
import net.minecraft.world.entity.ai.goal.LookAtPlayerGoal;
import net.minecraft.world.entity.ai.goal.RandomLookAroundGoal;
import net.minecraft.world.entity.ai.goal.WaterAvoidingRandomStrollGoal;
import net.minecraft.world.entity.player.Player;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.storage.ValueInput;
import net.minecraft.world.level.storage.ValueOutput;
import net.minecraft.world.phys.Vec3;

/**
 * An der Oberfläche ein normales kleines Tier. Unter der Erde bewegt er sich Feld für Feld
 * entlang einer Route und gräbt dabei, was im Weg ist.
 */
public class Mole extends PathfinderMob {
	private static final EntityDataAccessor<Boolean> DIGGING = SynchedEntityData.defineId(Mole.class, EntityDataSerializers.BOOLEAN);

	private static final int DIG_TICKS = 30;
	private static final double CRAWL_SPEED = 0.07;
	private static final double SCARED_SPEED = 0.2;
	private static final double SCARE_DISTANCE = 6.0;
	private static final double SCARE_DISTANCE_SNEAKING = 2.0;
	private static final int GIVE_UP_RETREAT_TICKS = 300;

	private final Burrow burrow = new Burrow();

	private boolean underground;
	private DayPhase phase;
	private boolean comesOutThisPhase;

	// Unter der Erde
	private final Deque<BlockPos> route = new ArrayDeque<>();
	private Direction heading = Direction.NORTH;
	private int digProgress;
	private int restTicks;
	private int stayDownTicks;

	// An der Oberfläche
	private int outsideTicks;
	private int retreatTicks;
	private boolean retreating;

	public Mole(EntityType<? extends Mole> type, Level level) {
		super(type, level);
	}

	public static AttributeSupplier.Builder createAttributes() {
		return Mob.createMobAttributes()
				.add(Attributes.MAX_HEALTH, 6.0)
				.add(Attributes.MOVEMENT_SPEED, 0.2);
	}

	@Override
	protected void registerGoals() {
		goalSelector.addGoal(0, new FloatGoal(this));
		goalSelector.addGoal(1, new WaterAvoidingRandomStrollGoal(this, 1.0));
		goalSelector.addGoal(2, new LookAtPlayerGoal(this, Player.class, 8.0F));
		goalSelector.addGoal(3, new RandomLookAroundGoal(this));
	}

	@Override
	protected void defineSynchedData(SynchedEntityData.Builder builder) {
		super.defineSynchedData(builder);
		builder.define(DIGGING, false);
	}

	public boolean isDigging() {
		return entityData.get(DIGGING);
	}

	public boolean isUnderground() {
		return underground;
	}

	public List<BlockPos> getHills() {
		return List.copyOf(burrow.hills);
	}

	@Override
	protected void customServerAiStep(ServerLevel level) {
		super.customServerAiStep(level);
		updatePhase(level);

		if (underground) {
			tickUnderground(level);
		} else {
			tickSurface(level);
		}
	}

	/** Beim Wechsel der Tageszeit wird einmal gewürfelt, ob er in dieser Phase herauskommt. */
	private void updatePhase(ServerLevel level) {
		DayPhase current = DayPhase.at(level.getDefaultClockTime());

		if (current != phase) {
			phase = current;
			comesOutThisPhase = random.nextFloat() < current.outsideChance();
		}
	}

	// ---------------------------------------------------------------- Oberfläche

	private void tickSurface(ServerLevel level) {
		if (!retreating && (!comesOutThisPhase || --outsideTicks <= 0 || isPlayerTooClose(level))) {
			startRetreat();
		}

		if (!retreating || !onGround() && !isInWater()) {
			return;
		}

		retreatTicks++;

		if (retreatTicks % 10 != 1) {
			return;
		}

		burrow.forgetMissingHills(level);
		BlockPos hill = burrow.nearestHill(cell());

		if (hill == null || retreatTicks > GIVE_UP_RETREAT_TICKS) {
			// Kein Hügel erreichbar: an Ort und Stelle eingraben oder woanders versuchen.
			if (!digIn(level) && getNavigation().isDone()) {
				wanderOff();
			}
		} else if (distanceToSqr(Vec3.atBottomCenterOf(hill)) < 1.5) {
			List<BlockPos> way = burrow.wayDown(level, hill);

			if (way.isEmpty()) {
				burrow.hills.remove(hill);
			} else {
				goUnderground(hill, way);
			}
		} else {
			getNavigation().moveTo(hill.getX() + 0.5, hill.getY(), hill.getZ() + 0.5, 1.8);
		}
	}

	private boolean isPlayerTooClose(ServerLevel level) {
		if (tickCount % 5 != 0) {
			return false;
		}

		Player player = level.getNearestPlayer(getX(), getY(), getZ(), SCARE_DISTANCE, EntitySelector.NO_CREATIVE_OR_SPECTATOR);
		return player != null && (!player.isShiftKeyDown() || distanceToSqr(player) < SCARE_DISTANCE_SNEAKING * SCARE_DISTANCE_SNEAKING);
	}

	private void startRetreat() {
		retreating = true;
		retreatTicks = 0;
		getNavigation().stop();
		updateControlFlags();
	}

	private boolean digIn(ServerLevel level) {
		BlockPos pos = cell();
		List<BlockPos> way = burrow.wayDown(level, pos);

		if (way.isEmpty() || !Burrow.canPlaceHill(level, pos)) {
			return false;
		}

		burrow.settle(pos);
		burrow.addHill(level, pos);
		goUnderground(pos, way);
		return true;
	}

	private void wanderOff() {
		getNavigation().moveTo(getX() + random.nextInt(9) - 4, getY(), getZ() + random.nextInt(9) - 4, 1.2);
	}

	private void goUnderground(BlockPos hill, List<BlockPos> way) {
		underground = true;
		retreating = false;
		stayDownTicks = 600 + random.nextInt(1200);
		getNavigation().stop();
		setRoute(way);
		route.addFirst(hill);
		updateControlFlags();
	}

	// ---------------------------------------------------------------- Unter der Erde

	private void tickUnderground(ServerLevel level) {
		setNoGravity(true);
		setDeltaMovement(Vec3.ZERO);
		stayDownTicks--;

		if (!route.isEmpty()) {
			followRoute(level);
			return;
		}

		entityData.set(DIGGING, false);

		// Jemand hat ihn ausgegraben.
		if (cell().getY() > Burrow.surfaceY(level, cell())) {
			comeOut();
			startRetreat();
			return;
		}

		if (--restTicks > 0) {
			return;
		}

		if (comesOutThisPhase && stayDownTicks <= 0 && random.nextInt(4) == 0 && headForSurface(level)) {
			return;
		}

		if (phase == DayPhase.DAY && random.nextInt(4) == 0) {
			restTicks = 200 + random.nextInt(400);
			return;
		}

		roam(level);
	}

	private void followRoute(ServerLevel level) {
		BlockPos next = route.peek();

		if (!Burrow.isOpen(level, next)) {
			boolean surfacing = route.size() == 1 && next.getY() > Burrow.surfaceY(level, next);

			if (surfacing && Burrow.canPlaceHill(level, next)) {
				burrow.addHill(level, next);
			} else if (Burrow.canDig(level, next)) {
				dig(level, next);
			} else {
				route.clear();
			}

			return;
		}

		Vec3 target = Vec3.atBottomCenterOf(next);
		Vec3 way = target.subtract(position());
		double speed = hurtTime > 0 ? SCARED_SPEED : CRAWL_SPEED;
		boolean arrived = way.length() <= speed;
		Vec3 step = arrived ? target : position().add(way.normalize().scale(speed));

		if (way.horizontalDistanceSqr() > 0.001) {
			face(way);
		}

		setPos(step);

		if (!arrived) {
			return;
		}

		route.poll();

		if (route.isEmpty() && next.getY() > Burrow.surfaceY(level, next)) {
			if (!level.getBlockState(next).is(MoleMod.MOLEHILL)) {
				burrow.addHill(level, next);
			}

			comeOut();
		}
	}

	private void dig(ServerLevel level, BlockPos pos) {
		entityData.set(DIGGING, true);
		face(Vec3.atBottomCenterOf(pos).subtract(position()));

		if (++digProgress % 8 == 0) {
			BlockState state = level.getBlockState(pos);
			Vec3 center = Vec3.atCenterOf(pos);
			level.sendParticles(new BlockParticleOption(ParticleTypes.BLOCK, state), center.x, center.y, center.z, 6, 0.25, 0.25, 0.25, 0.0);
			playSound(SoundEvents.ROOTED_DIRT_HIT, 0.4F, 0.8F + random.nextFloat() * 0.3F);
		}

		if (digProgress >= DIG_TICKS) {
			digProgress = 0;
			burrow.dug++;
			level.removeBlock(pos, false);
			playSound(SoundEvents.ROOTED_DIRT_BREAK, 0.4F, 0.8F);
			entityData.set(DIGGING, false);
		}
	}

	/** Nachts mal durch einen vorhandenen Hügel, mal durch einen neuen. */
	private boolean headForSurface(ServerLevel level) {
		burrow.forgetMissingHills(level);
		BlockPos pos = cell();
		boolean preferNew = burrow.hills.isEmpty() || burrow.hills.size() < Burrow.MAX_HILLS && random.nextInt(3) == 0;
		List<BlockPos> way = preferNew ? burrow.newShaft(level, pos) : burrow.routeToHill(level, pos);

		if (way.isEmpty()) {
			way = preferNew ? burrow.routeToHill(level, pos) : burrow.newShaft(level, pos);
		}

		setRoute(way);
		return !way.isEmpty();
	}

	/** Ein Feld weiter: meist geradeaus, manchmal abbiegen, umdrehen nur wenn nichts anderes geht. */
	private void roam(ServerLevel level) {
		List<Direction> options = new ArrayList<>(Direction.allShuffled(random));
		options.remove(heading);
		options.remove(heading.getOpposite());
		options.add(random.nextInt(4) == 0 ? options.size() : 0, heading);
		options.add(heading.getOpposite());

		for (Direction direction : options) {
			if (burrow.canContinue(level, cell(), direction, true)) {
				if (direction.getAxis().isHorizontal()) {
					heading = direction;
				}

				setRoute(List.of(cell().relative(direction)));
				restTicks = random.nextInt(5) == 0 ? 40 + random.nextInt(80) : 5;
				return;
			}
		}

		restTicks = 100;
	}

	private void setRoute(Collection<BlockPos> way) {
		route.clear();
		route.addAll(way);
		digProgress = 0;
	}

	private void comeOut() {
		underground = false;
		retreating = false;
		outsideTicks = 600 + random.nextInt(1200);
		entityData.set(DIGGING, false);
		setNoGravity(false);
		setPos(getX(), cell().getY() + MolehillBlock.HEIGHT, getZ());
		updateControlFlags();
	}

	/** Feld, in dem er steht. Ackerboden ist etwas niedriger als ein Block, daher der kleine Aufschlag. */
	private BlockPos cell() {
		return BlockPos.containing(getX(), getY() + 0.2, getZ());
	}

	private void face(Vec3 way) {
		if (way.horizontalDistanceSqr() > 0.001) {
			float yaw = (float) Math.toDegrees(Math.atan2(way.z, way.x)) - 90.0F;
			setYRot(yaw);
			setYBodyRot(yaw);
			setYHeadRot(yaw);
		}
	}

	// ---------------------------------------------------------------- Allgemeines

	/** Unter der Erde und auf der Flucht steuert der Maulwurf sich selbst, nicht die normalen Ziele. */
	@Override
	protected void updateControlFlags() {
		super.updateControlFlags();

		if (underground || retreating) {
			goalSelector.setControlFlag(Goal.Flag.MOVE, false);
		}

		if (underground) {
			goalSelector.setControlFlag(Goal.Flag.LOOK, false);
			goalSelector.setControlFlag(Goal.Flag.JUMP, false);
		}
	}

	@Override
	public boolean hurtServer(ServerLevel level, DamageSource source, float amount) {
		boolean hurt = super.hurtServer(level, source, amount);

		if (hurt && !underground && !retreating) {
			startRetreat();
		}

		return hurt;
	}

	@Override
	public boolean isPushable() {
		return !underground && super.isPushable();
	}

	@Override
	public boolean removeWhenFarAway(double distanceSquared) {
		return false;
	}

	@Override
	protected SoundEvent getAmbientSound() {
		return SoundEvents.RABBIT_AMBIENT;
	}

	@Override
	protected SoundEvent getHurtSound(DamageSource source) {
		return SoundEvents.RABBIT_HURT;
	}

	@Override
	protected SoundEvent getDeathSound() {
		return SoundEvents.RABBIT_DEATH;
	}

	@Override
	protected float getSoundVolume() {
		return 0.4F;
	}

	@Override
	protected void addAdditionalSaveData(ValueOutput output) {
		super.addAdditionalSaveData(output);
		output.putBoolean("Underground", underground);
		output.putInt("StayDownTicks", stayDownTicks);
		output.putInt("OutsideTicks", outsideTicks);
		output.putInt("Dug", burrow.dug);
		output.storeNullable("Home", BlockPos.CODEC, burrow.home);
		output.store("Hills", BlockPos.CODEC.listOf(), List.copyOf(burrow.hills));

		if (phase != null) {
			output.putString("Phase", phase.name());
			output.putBoolean("ComesOut", comesOutThisPhase);
		}
	}

	@Override
	protected void readAdditionalSaveData(ValueInput input) {
		super.readAdditionalSaveData(input);
		underground = input.getBooleanOr("Underground", false);
		stayDownTicks = input.getIntOr("StayDownTicks", 0);
		outsideTicks = input.getIntOr("OutsideTicks", 0);
		burrow.dug = input.getIntOr("Dug", 0);
		burrow.home = input.read("Home", BlockPos.CODEC).orElse(null);
		burrow.hills.clear();
		input.read("Hills", BlockPos.CODEC.listOf()).ifPresent(burrow.hills::addAll);
		String savedPhase = input.getStringOr("Phase", "");
		phase = List.of(DayPhase.values()).stream().filter(p -> p.name().equals(savedPhase)).findFirst().orElse(null);
		comesOutThisPhase = input.getBooleanOr("ComesOut", false);
	}
}
